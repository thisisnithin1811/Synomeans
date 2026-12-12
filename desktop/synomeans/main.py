"""Synomeans desktop app: meanings & synonyms for any word, in any app.

  Alt + click a word      -> meaning in that sentence + synonyms (click one to swap it in, in text boxes)
  Tap Ctrl twice          -> explain the selected text (or the word under the mouse)
  Type in any text box    -> a small hint offers synonyms for uncommon words you just typed
"""
from __future__ import annotations

import re
import sys
import threading
import traceback
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtGui import QAction
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from . import ai as AI
from . import dictionary as D
from . import settings as S
from . import winutil
from .hooks import Hooks
from .screen_text import ScreenText
from .ui import Card, HomeWindow, Hint, SentencePanel, app_icon
from .wordlists import is_interesting

IPC_NAME = "SynomeansApp"
TYPING_PAUSE_MS = 350  # offer synonyms this soon after you finish a word


def _ai_only(text, sentence, provider, api_key, model, free):
    """The AI's answer for a word or phrase the built-in dictionary doesn't know."""
    res = AI.explain(text, sentence, api_key, model, provider)
    if res.get("error"):
        return {**free, "aiError": res["error"]}
    return AI.merge({"word": text, "lemma": text.lower(), "pos": "", "others": [], "freq": None,
                     "best": None, "synonyms": []}, res, text, provider)


def log_error(*parts):
    try:
        with open(S.DIR / "log.txt", "a", encoding="utf-8") as f:
            f.write(" ".join(str(p) for p in parts) + "\n")
    except OSError:
        pass


def speak(word: str):
    def run():
        try:
            import comtypes
            import comtypes.client
            comtypes.CoInitialize()
            comtypes.client.CreateObject("SAPI.SpVoice").Speak(word)
            comtypes.CoUninitialize()
        except Exception as e:
            log_error("speak", e)
    threading.Thread(target=run, daemon=True).start()


class Controller(QObject):
    invoke = Signal(object)  # run a callable on the UI thread
    altClick = Signal(int, int)
    doubleCtrl = Signal(int, int)
    mouseDown = Signal(int, int)
    wordTyped = Signal()
    keyTyped = Signal()
    escape = Signal()

    def __init__(self, app: QApplication, background: bool):
        super().__init__()
        self.app = app
        self.s = S.Settings()
        if getattr(sys, "frozen", False) and "start_with_windows" not in self.s.saved_keys:
            self.s["start_with_windows"] = S.is_start_with_windows()  # respect the installer's choice
        self.invoke.connect(lambda fn: fn())
        self.fix_misplaced_keys()
        self.pool = ThreadPoolExecutor(max_workers=6, thread_name_prefix="lookup")
        self.st = ScreenText()
        self.st.warm_up()

        self.card, self.panel, self.hint = Card(), SentencePanel(), Hint()
        self.home = HomeWindow(self.s, S.load_history())
        self.token = 0
        self.stack = []
        self.current = None
        self.panel_items = []
        self.panel_target = None
        self.typing_hit = None
        self.typing_res = None
        self.last_hint = ""
        self.paused = False

        # popups
        self.card.view.chipClicked.connect(self.on_card_chip)
        self.card.view.backClicked.connect(self.on_card_back)
        self.card.view.speakClicked.connect(speak)
        self.panel.wordClicked.connect(self.on_panel_word)
        self.panel.chipClicked.connect(self.on_panel_chip)
        self.hint.chipClicked.connect(self.on_hint_chip)
        self.hint.wordClicked.connect(self.on_hint_word)
        self.hint.allClicked.connect(self.on_hint_all)

        # home window
        self.home.searchRequested.connect(self.search)
        self.home.result.chipClicked.connect(lambda w: (self.home.search.setText(w), self.search(w)))
        self.home.result.speakClicked.connect(speak)
        self.home.settingChanged.connect(self.on_setting)
        self.home.saveKey.connect(self.on_save_key)
        self.home.pauseToggled.connect(self.set_paused)

        # system-wide hooks
        self.hooks = Hooks()
        self.hooks.alt_click_enabled = bool(self.s["alt_click"])
        self.hooks.double_ctrl_enabled = bool(self.s["double_ctrl"])
        self.hooks.on_alt_click = self.altClick.emit
        self.hooks.on_double_ctrl = self.doubleCtrl.emit
        self.hooks.on_mouse_down = self.mouseDown.emit
        self.hooks.on_word_typed = self.wordTyped.emit
        self.hooks.on_key_typed = self.keyTyped.emit
        self.hooks.on_escape = self.escape.emit
        self.altClick.connect(self.on_alt_click)
        self.doubleCtrl.connect(self.on_double_ctrl)
        self.mouseDown.connect(self.on_mouse_down)
        self.wordTyped.connect(self.on_word_typed)
        self.keyTyped.connect(self.on_key_typed)
        self.escape.connect(self.close_popups)
        self.hooks.start()

        self.typing_timer = QTimer(self, singleShot=True, timeout=self.check_typing)
        self.pending = None
        self.autoclose = QTimer(self, singleShot=True, timeout=self.card.close_popup)

        self.make_tray()
        self.bg(D.offline.warm_up)  # load the offline dictionary and model now, not on the first click
        try:
            S.ensure_start_menu_shortcut()
        except Exception as e:
            log_error("shortcut", e)
        if self.s["start_with_windows"]:
            try:
                S.set_start_with_windows(True)  # keeps the path current if the app moved
            except OSError as e:
                log_error("startup", e)
        if not background or not self.s["welcomed"]:
            self.home.bring_to_front()
            self.s["welcomed"] = True

    # ------------------------------------------------------------ plumbing
    def bg(self, fn, *args, then=None):
        fut = self.pool.submit(fn, *args)
        self._done(fut, then)

    def com(self, fn, *args, then=None):
        fut = self.st.submit(fn, *args)
        self._done(fut, then)

    def _done(self, fut, then):
        def cb(f):
            try:
                res = f.result()
            except Exception:
                log_error(traceback.format_exc())
                return
            if then:
                self.invoke.emit(lambda: then(res))
        fut.add_done_callback(cb)

    def ai_on(self) -> bool:
        return bool(self.s.api_key)

    def popups_contain(self, x, y):
        return any(p.contains_point(x, y) for p in (self.card, self.panel, self.hint))

    def close_popups(self):
        for p in (self.card, self.panel, self.hint):
            p.close_popup()
        self.token += 1

    # ------------------------------------------------------------ tray
    def make_tray(self):
        self.tray = QSystemTrayIcon(app_icon(), self.app)
        self.tray.setToolTip("Synomeans — Alt + click any word")
        menu = QMenu()
        a_open = QAction("Open Synomeans", menu, triggered=self.home.bring_to_front)
        self.a_pause = QAction("Pause", menu, checkable=True, triggered=self.set_paused)
        a_quit = QAction("Quit", menu, triggered=self.quit)
        menu.addAction(a_open)
        menu.addAction(self.a_pause)
        menu.addSeparator()
        menu.addAction(a_quit)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda reason: self.home.bring_to_front()
                                    if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick) else None)
        self.tray.show()
        self._menu = menu

    def set_paused(self, paused: bool):
        self.paused = bool(paused)
        self.hooks.paused = self.paused
        self.a_pause.setChecked(self.paused)
        self.home.pause.blockSignals(True)
        self.home.pause.setChecked(not self.paused)
        self.home.pause.blockSignals(False)
        self.tray.setToolTip("Synomeans — paused" if self.paused else "Synomeans — Alt + click any word")
        if self.paused:
            self.close_popups()

    def quit(self):
        self.hooks.stop()
        self.st._ocr.stop()
        self.tray.hide()
        self.app.quit()

    # ------------------------------------------------------------ settings
    def on_setting(self, key, value):
        self.s[key] = bool(value)
        if key == "alt_click":
            self.hooks.alt_click_enabled = bool(value)
        elif key == "double_ctrl":
            self.hooks.double_ctrl_enabled = bool(value)
        elif key == "start_with_windows":
            try:
                S.set_start_with_windows(bool(value))
            except OSError as e:
                log_error("startup", e)

    def fix_misplaced_keys(self):
        """Move a key saved under the wrong AI (e.g. a Groq gsk_ key saved as Grok) to the right one."""
        try:
            for prov in list(S.KEY_FIELD):
                key = self.s.get_key(prov)
                owner = AI.provider_for_key(key)
                if key and owner and owner != prov:
                    if not self.s.get_key(owner):
                        self.s.set_key(owner, key)
                    self.s.set_key(prov, "")
                    if self.s["ai_provider"] == prov:
                        self.s["ai_provider"] = owner
        except Exception as e:
            log_error("keys", e)

    def on_save_key(self, provider, key, model):
        """Save (or remove) the optional AI key (Groq, Claude or Grok), then check it with one tiny look-up."""
        note = ""
        owner = AI.provider_for_key(key)
        if owner and owner != provider:
            # e.g. a Groq key (gsk_…) pasted under Grok: save it where it belongs
            note = f"That's a {AI.PROVIDERS[owner]['label']} key, so it was saved under {AI.provider_name(owner)}. "
            provider, model = owner, self.s.get_model(owner)
            if self.s.get_key(provider) == key.strip():
                self.s.set_key(provider, "")
            self.home.select_provider(owner)
        name = AI.provider_name(provider)
        self.s.set_key(provider, key)
        self.s.set_model(provider, model)
        self.s["ai_provider"] = provider  # the AI chosen last is the one in use
        if not key.strip():
            self.home.set_key_status(f"{name} key removed. Synomeans uses its built-in dictionary only.")
            return
        self.home.set_key_status(f"{note}Saved. Checking the key with {name}…")

        def done(err):
            if err:
                self.home.set_key_status(f"{note}Saved, but it didn't work: {err}", error=True)
            else:
                self.home.set_key_status(f"{note}AI is on. Alt + click and phrase look-ups are now checked by {name}.")
        self.bg(AI.test_key, key.strip(), model, provider, then=done)

    # ------------------------------------------------------------ Alt + click
    def on_mouse_down(self, x, y):
        if not self.popups_contain(x, y):
            if self.card.isVisible() or self.panel.isVisible():
                self.close_popups()
            self.hint.close_popup()

    def on_alt_click(self, x, y):
        if self.popups_contain(x, y):
            return
        self.hint.close_popup()
        self.panel.close_popup()
        self.token += 1
        tok = self.token
        anchor = (x - 12, y - 14, x + 12, y + 12)

        self.pending = tok

        def slow():  # OCR can take a moment: show that we're on it
            if tok == self.token and self.pending == tok:
                self.card.view.show_loading("", note="Reading the word…")
                self.card.show_at(anchor)
        QTimer.singleShot(160, slow)
        self.com(self.st.word_at, x, y, bool(self.s["ocr"]), then=lambda hit: self.on_hit(hit, tok, anchor))

    def on_hit(self, hit, tok, anchor):
        self.pending = None
        if tok != self.token:
            return
        if not hit:
            self.card.view.show_message("No word here", "Couldn't find a word under the mouse. Hold Alt and click right on a word.")
            self.card.show_at(anchor)
            self.autoclose.start(2500)
            return
        self.autoclose.stop()
        self.stack = []
        target = hit if hit.get("editable") else None
        self.show_word(hit["word"], hit["ctx"], hit["rect"], target, hit.get("source", ""))

    def show_word(self, word, ctx, anchor, target=None, source="", on_unknown=None):
        """Card for a word or phrase. Shows the built-in dictionary's meaning at once; with the optional
        AI on, Claude's answer then replaces it. `on_unknown` runs if nobody knows the phrase."""
        self.token += 1
        tok = self.token
        self.card.view.show_loading(word, can_back=bool(self.stack))
        self.card.show_at(anchor)
        self.current = dict(word=word, ctx=ctx, anchor=anchor, target=target, source=source, res=None)
        cur = self.current
        sentence = (ctx or {}).get("sentence", "")

        def remember(res):
            if res.get("best"):
                S.add_history(res.get("baseForm") or res.get("lemma") or cur["word"], res["best"]["def"])
                self.home.set_history(S.load_history())

        def ai_done(res, free):
            if tok != self.token:
                return
            if not res.get("best") and on_unknown:
                self.card.close_popup()
                on_unknown()
                return
            cur["res"] = res
            self.render_current()
            remember(res)

        def done(res):
            if tok != self.token:
                return
            if res.get("word") and res["word"].lower() != word.lower():
                cur["word"] = res["word"]  # the word is part of a phrase ("give up"): explain the phrase
                cur["target"] = None       # swapping a whole phrase in a text box isn't supported
            known = bool(res.get("best"))
            if self.ai_on():
                provider, key, model = self.s.ai
                if known:
                    cur["res"] = {**res, "aiPending": AI.provider_name(provider)}
                    self.render_current()
                    remember(res)
                text = cur["word"]
                self.bg(lambda: AI.merge(res, AI.explain(text, sentence, key, model, provider), text, provider)
                        if known else _ai_only(text, sentence, provider, key, model, res),
                        then=lambda r: ai_done(r, res))
                return
            if not known and on_unknown:
                self.card.close_popup()
                on_unknown()
                return
            cur["res"] = res
            self.render_current()
            remember(res)
        self.bg(D.lookup, word, ctx, " " not in word, then=done)

    def render_current(self):
        c = self.current
        res = c["res"]
        chips = None
        if c["target"] is not None:
            chips = [D.inflect_like(c["word"], res.get("lemma"), s) for s in res.get("synonyms") or []]
        self.card.view.show_result(c["word"], c["ctx"], res, replace_mode=c["target"] is not None,
                                   can_back=bool(self.stack), chips=chips, source=c["source"])

    def on_card_chip(self, word):
        c = self.current
        if not c:
            return
        if c["target"] is not None:
            t = c["target"]
            self.card.close_popup()
            self.com(self.st.replace, t.get("_range"), t.get("rect"), word, t.get("trailing", 0))
            self.last_hint = word.lower()
        else:
            self.stack.append(c)
            ctx = dict(c["ctx"] or {})
            if ctx.get("sentence"):
                ctx["sentence"] = re.sub(rf"\b{re.escape(c['word'])}\b", word, ctx["sentence"], count=1)
            self.show_word(word, ctx, c["anchor"], None)

    def on_card_back(self):
        if self.stack:
            self.token += 1
            self.current = self.stack.pop()
            self.render_current()

    # ------------------------------------------------------------ Ctrl Ctrl
    def on_double_ctrl(self, x, y):
        if self.paused:
            return

        def got(sel):
            text = re.sub(r"\s+", " ", (sel or {}).get("text", "")).strip()
            n = len(D.WORD_RE.findall(text))
            rect = (sel or {}).get("rect") or (x - 12, y - 14, x + 12, y + 12)
            if 1 <= n <= 5 and len(text) <= 60:
                # a word or short phrase ("ice cream", "give up", "break the ice"): explain it as one thing
                phrase = re.sub(r"^[^A-Za-z]+|[^A-Za-z]+$", "", text)
                self.close_popups()
                self.stack = []
                self.show_word(phrase, (sel or {}).get("ctx") or {}, rect, None,
                               on_unknown=(lambda: self.explain(text, rect, all_words=True)) if n > 1 else None)
            elif n > 5:
                self.explain(text, rect)
            else:
                self.on_alt_click(x, y)
        self.com(self.st.selection, then=got)

    # ------------------------------------------------------------ explain several words
    def explain(self, text, anchor, typing_hit=None, all_words=False):
        """Panel with the meaning of each harder word in `text` (every word, if all_words)."""
        self.close_popups()
        self.panel_target = typing_hit
        seen, items = set(), []
        for m in D.WORD_RE.finditer(text):
            w = m.group().rstrip("'’")
            if w.lower() in seen or (all_words and (len(w) < 3 or w.lower() in D.STOP)) \
                    or (not all_words and not is_interesting(w)):
                continue
            seen.add(w.lower())
            sent, start = D.sentence_around(text, m.start())
            items.append(dict(word=w, ctx=D.ctx_for(sent, m.start() - start), res=None))
            if len(items) >= 12:
                break
        self.panel_items = items
        sentence = text if len(text) < 400 else text[:400] + "…"
        title = "Words in this sentence" if typing_hit else "Words in this text"
        self.panel.start(title, sentence, [i["word"] for i in items], replace_mode=typing_hit is not None)
        self.panel.show_at(anchor)
        tok = self.token

        for i, it in enumerate(items):
            def done(res, i=i, it=it):
                if tok != self.token:
                    return
                it["res"] = res
                if not all_words and D.is_everyday(res) and len(items) > 1:
                    self.panel.drop(i)
                    return
                syns = (res.get("synonyms") or [])[:4]
                if typing_hit:
                    syns = [D.inflect_like(it["word"], res.get("lemma"), s) for s in syns]
                self.panel.fill(i, res, syns)
            self.bg(D.lookup, it["word"], it["ctx"], then=done)

    def on_panel_word(self, i):
        it = self.panel_items[i]
        anchor = self.panel.anchor
        self.panel.close_popup()
        self.stack = []
        if self.panel_target:
            def got(rng):
                t = dict(_range=rng, rect=None, trailing=0) if rng else None
                self.show_word(it["word"], it["ctx"], anchor, t)
            self.com(self.st.range_for_word, self.panel_target, it["word"], then=got)
        else:
            self.show_word(it["word"], it["ctx"], anchor, None)

    def on_panel_chip(self, i, word):
        it = self.panel_items[i]
        if self.panel_target:
            hit = self.panel_target
            self.panel.close_popup()

            def got(rng):
                if rng:
                    self.st.submit(self.st.replace, rng, None, word, 0)
            self.com(self.st.range_for_word, hit, it["word"], then=got)
        else:
            anchor = self.panel.anchor
            self.panel.close_popup()
            self.stack = []
            self.show_word(word, it["ctx"], anchor, None)

    # ------------------------------------------------------------ typing assistant
    def on_word_typed(self):
        if self.s["typing"] and not self.paused:
            self.typing_timer.start(TYPING_PAUSE_MS)

    def on_key_typed(self):
        if self.typing_timer.isActive():
            self.typing_timer.start(TYPING_PAUSE_MS)

    def check_typing(self):
        if self.card.isVisible() or self.panel.isVisible():
            return

        def got(hit):
            if not hit or not is_interesting(hit["word"]):
                return
            key = f"{hit['word'].lower()}|{hit['ctx'].get('sentence', '')[:60]}"
            if key == self.last_hint or hit["word"].lower() == self.last_hint:
                return
            self.last_hint = key

            def done(res):
                if not res.get("best") or D.is_everyday(res, D.TYPING_MAX) or not res.get("synonyms"):
                    return
                self.typing_hit, self.typing_res = hit, res
                syns = [D.inflect_like(hit["word"], res.get("lemma"), s) for s in res["synonyms"][:4]]
                self.hint.show_hint(hit["word"], res["best"]["def"], syns, hit["rect"])
            self.bg(D.lookup, hit["word"], hit["ctx"], then=done)
        self.com(self.st.caret_word, then=got)

    def on_hint_chip(self, word):
        hit = self.typing_hit
        self.hint.close_popup()
        if hit:
            self.last_hint = word.lower()
            self.com(self.st.replace, hit.get("_range"), hit.get("rect"), word, hit.get("trailing", 0))

    def on_hint_word(self):
        hit = self.typing_hit
        self.hint.close_popup()
        if hit:
            self.stack = []
            self.show_word(hit["word"], hit["ctx"], hit["rect"], hit)

    def on_hint_all(self):
        hit = self.typing_hit
        self.hint.close_popup()
        if hit:
            self.explain(hit.get("sentence") or hit["ctx"].get("sentence", ""), hit["rect"], typing_hit=hit)

    # ------------------------------------------------------------ home search
    def search(self, word):
        word = (word or "").strip()
        if not word:
            return
        self.home.result_card.setVisible(True)
        self.home.result.show_loading(word)

        def done(res):
            self.home.result.show_result(word, {}, res)
            if res.get("best"):
                S.add_history(res.get("lemma") or word, res["best"]["def"])
                self.home.set_history(S.load_history())
        self.bg(D.lookup, word, {}, then=done)


def main():
    background = "--background" in sys.argv
    app = QApplication(sys.argv)
    app.setApplicationName("Synomeans")
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(app_icon())

    # one copy only: a second launch just opens the window of the running one
    sock = QLocalSocket()
    sock.connectToServer(IPC_NAME)
    if sock.waitForConnected(300):
        sock.write(b"show")
        sock.flush()
        sock.waitForBytesWritten(300)
        return 0
    QLocalServer.removeServer(IPC_NAME)
    server = QLocalServer()
    server.listen(IPC_NAME)

    def excepthook(t, v, tb):
        log_error("".join(traceback.format_exception(t, v, tb)))
    sys.excepthook = excepthook

    ctl = Controller(app, background)
    server.newConnection.connect(lambda: (server.nextPendingConnection(), ctl.home.bring_to_front()))
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
