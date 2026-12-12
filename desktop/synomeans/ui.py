"""Synomeans windows: the meaning card, the 'words in this sentence' panel, the typing hint and the home window."""
from __future__ import annotations

import html
import re
from pathlib import Path

from PySide6.QtCore import QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QFont, QIcon, QPixmap
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFrame, QGraphicsDropShadowEffect, QHBoxLayout,
                               QLabel, QLayout, QLineEdit, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout,
                               QWidget, QWidgetItem)

from . import ai as AI
from . import winutil

ASSETS = Path(__file__).with_name("assets")
FONT = "Segoe UI Variable Text, Segoe UI, sans-serif"

LIGHT = dict(bg="#ffffff", fg="#1f2937", strong="#0f172a", muted="#64748b", faint="#94a3b8", border="#e5e7eb",
             accent="#0f766e", accent2="#14b8a6", best_bg="#f0fdfa", best_fg="#134e4a", chip_bg="#f0fdfa",
             chip_fg="#115e59", chip_border="#99f6e4", tag_bg="#ccfbf1", tag_fg="#0f766e", hover="#f1f5f9",
             mark="#fef08a", mark_fg="#0f172a", ai_bg="#ede9fe", ai_fg="#6d28d9", input="#ffffff", window="#f8fafc")
DARK = dict(bg="#1e293b", fg="#e2e8f0", strong="#f8fafc", muted="#94a3b8", faint="#64748b", border="#334155",
            accent="#2dd4bf", accent2="#14b8a6", best_bg="#134e4a", best_fg="#ccfbf1", chip_bg="#134e4a",
            chip_fg="#ccfbf1", chip_border="#0f766e", tag_bg="#134e4a", tag_fg="#5eead4", hover="#334155",
            mark="#854d0e", mark_fg="#fef9c3", ai_bg="#4c1d95", ai_fg="#ddd6fe", input="#0f172a", window="#0f172a")


def theme():
    return DARK if winutil.apps_use_dark_theme() else LIGHT


def esc(s) -> str:
    return html.escape(str(s or ""))


def app_icon() -> QIcon:
    return QIcon(str(ASSETS / "icon.png"))


# ------------------------------------------------------------------ flow layout (chips wrap)

class FlowLayout(QLayout):
    def __init__(self, parent=None, spacing=6):
        super().__init__(parent)
        self._items = []
        self._sp = spacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, i):
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i):
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return self._layout(QRect(0, 0, w, 0), True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._layout(rect, False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        s = QSize()
        for it in self._items:
            if it.widget() is not None:
                it.widget().ensurePolished()
            s = s.expandedTo(it.minimumSize())
        return s

    def _layout(self, rect, test):
        x, y, line_h = rect.x(), rect.y(), 0
        for it in self._items:
            w = it.widget()
            if w is not None:
                w.ensurePolished()  # apply the stylesheet (padding) before measuring, or chips overlap
            hint = it.sizeHint()
            if x + hint.width() > rect.right() + 1 and line_h > 0:
                x, y, line_h = rect.x(), y + line_h + self._sp, 0
            if not test:
                it.setGeometry(QRect(QPoint(x, y), hint))
            x += hint.width() + self._sp
            line_h = max(line_h, hint.height())
        return y + line_h - rect.y()


def clear_layout(layout):
    """Remove everything from a layout now. Widgets are hidden and detached at once, so the old
    content never stays on screen under the new one (deleteLater alone leaves it for a moment)."""
    while layout.count():
        it = layout.takeAt(0)
        w = it.widget()
        if w:
            w.hide()
            w.setParent(None)
            w.deleteLater()
        elif it.layout():
            clear_layout(it.layout())
            it.layout().deleteLater()


# ------------------------------------------------------------------ shared stylesheet

def stylesheet(t) -> str:
    return f"""
    * {{ font-family: {FONT}; color: {t['fg']}; }}
    #panel {{ background: {t['bg']}; border: 1px solid {t['border']}; border-radius: 14px; }}
    #word {{ font-size: 20px; font-weight: 700; color: {t['strong']}; }}
    #wordsm {{ font-size: 15px; font-weight: 700; color: {t['strong']}; }}
    #phon {{ color: {t['muted']}; font-size: 13px; }}
    #label {{ color: {t['faint']}; font-size: 11px; font-weight: 700; letter-spacing: 1px; }}
    #hint {{ color: {t['faint']}; font-size: 11px; }}
    #best {{ background: {t['best_bg']}; color: {t['best_fg']}; border-left: 3px solid {t['accent2']};
             border-radius: 8px; padding: 8px 10px; font-size: 14px; }}
    #ex {{ color: {t['muted']}; font-style: italic; font-size: 13px; }}
    #sent {{ color: {t['muted']}; font-size: 12px; }}
    #muted {{ color: {t['muted']}; font-size: 12.5px; }}
    #tag {{ background: {t['tag_bg']}; color: {t['tag_fg']}; border-radius: 6px; padding: 1px 7px;
            font-size: 10.5px; font-weight: 700; }}
    #aitag {{ background: {t['ai_bg']}; color: {t['ai_fg']}; border-radius: 6px; padding: 1px 7px;
              font-size: 10.5px; font-weight: 700; }}
    QPushButton#chip {{ background: {t['chip_bg']}; color: {t['chip_fg']}; border: 1px solid {t['chip_border']};
                        border-radius: 12px; padding: 3px 11px; font-size: 13px; }}
    QPushButton#chip:hover {{ background: {t['accent2']}; border-color: {t['accent2']}; color: white; }}
    QPushButton#icon {{ background: transparent; border: none; border-radius: 7px; color: {t['muted']};
                        font-size: 14px; min-width: 26px; min-height: 26px; }}
    QPushButton#icon:hover {{ background: {t['hover']}; color: {t['strong']}; }}
    QPushButton#link {{ background: transparent; border: none; color: {t['accent']}; font-weight: 600;
                        font-size: 13px; text-align: left; padding: 0; }}
    QPushButton#link:hover {{ text-decoration: underline; }}
    QPushButton#wordlink {{ background: transparent; border: none; color: {t['strong']}; font-weight: 700;
                            font-size: 14.5px; text-align: left; padding: 0; }}
    QPushButton#wordlink:hover {{ color: {t['accent']}; text-decoration: underline; }}
    #sep {{ background: {t['border']}; max-height: 1px; min-height: 1px; }}
    """


class Popup(QWidget):
    """Frameless, always-on-top, never steals focus from the app you're typing in."""
    closed = Signal()

    def __init__(self, width=360):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.t = theme()
        self.setStyleSheet(stylesheet(self.t))
        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 10, 14, 18)  # room for the shadow
        self.panel = QFrame(objectName="panel")
        self.panel.setFixedWidth(width)
        sh = QGraphicsDropShadowEffect(self.panel)
        sh.setBlurRadius(28)
        sh.setOffset(0, 6)
        sh.setColor(QColor(15, 23, 42, 70))
        self.panel.setGraphicsEffect(sh)
        outer.addWidget(self.panel)
        self.body = QVBoxLayout(self.panel)
        self.body.setContentsMargins(16, 12, 16, 12)
        self.body.setSpacing(6)
        self.anchor = None
        self._align_right = False

    def show_at(self, anchor, align_right=False):
        self.anchor, self._align_right = anchor, align_right
        self.relayout()

    def relayout(self):
        if self.anchor is None:
            return
        self.adjustSize()
        if not self.isVisible():
            self.show()
        hwnd = int(self.winId())
        # anchor is in physical pixels; the window has shadow margins around the panel
        l, t, r, b = self.anchor
        dpr = self.devicePixelRatioF()
        m = int(14 * dpr)
        winutil.place_near(hwnd, (l - m, t - int(18 * dpr), r + m, b - int(4 * dpr)), gap=0,
                           align_right=self._align_right)

    def contains_point(self, x, y) -> bool:
        return self.isVisible() and winutil.point_in_window(int(self.winId()), x, y)

    def close_popup(self):
        if self.isVisible():
            self.hide()
            self.closed.emit()


def icon_button(text, tip) -> QPushButton:
    b = QPushButton(text, objectName="icon")
    b.setToolTip(tip)
    b.setCursor(Qt.PointingHandCursor)
    b.setFocusPolicy(Qt.NoFocus)
    return b


def chip(text, on_click) -> QPushButton:
    b = QPushButton(text, objectName="chip")
    b.setCursor(Qt.PointingHandCursor)
    b.setFocusPolicy(Qt.NoFocus)
    b.clicked.connect(lambda: on_click(text))
    return b


def tag(text, ai=False) -> QLabel:
    lab = QLabel(text.upper(), objectName="aitag" if ai else "tag")
    lab.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
    return lab


def section(text, hint="") -> QLabel:
    lab = QLabel(f"{esc(text.upper())}" + (f"&nbsp;&nbsp;<span style='font-weight:400;letter-spacing:0'>{esc(hint)}</span>" if hint else ""),
                 objectName="label")
    return lab


def wrap(text, name, rich=False) -> QLabel:
    lab = QLabel(objectName=name)
    lab.setTextFormat(Qt.RichText if rich else Qt.PlainText)
    lab.setText(text)
    lab.setWordWrap(True)
    lab.setTextInteractionFlags(Qt.TextSelectableByMouse if not rich else Qt.NoTextInteraction)
    return lab


def highlight(sentence: str, word: str, t) -> str:
    s = sentence if len(sentence) < 240 else sentence[:240] + "…"
    out = esc(s)
    return re.sub(rf"\b({re.escape(esc(word))})\b",
                  rf"<span style='background:{t['mark']};color:{t['mark_fg']}'>&nbsp;\1&nbsp;</span>", out, count=1, flags=re.I)


# ------------------------------------------------------------------ the word view (used by the card and the home window)

class WordView(QWidget):
    chipClicked = Signal(str)
    backClicked = Signal()
    closeClicked = Signal()
    speakClicked = Signal(str)
    changed = Signal()

    def __init__(self, t, closable=True):
        super().__init__()
        self.t = t
        self.closable = closable
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(6)

    def _header(self, word, phonetic="", can_back=False, speak=True):
        row = QHBoxLayout()
        row.setSpacing(6)
        if can_back:
            b = icon_button("‹", "Back")
            b.setStyleSheet("font-size: 20px;")
            b.clicked.connect(self.backClicked.emit)
            row.addWidget(b)
        w = QLabel(esc(word), objectName="word")
        w.setTextInteractionFlags(Qt.TextSelectableByMouse)
        row.addWidget(w)
        if phonetic:
            row.addWidget(QLabel(esc(phonetic), objectName="phon"))
        if speak:
            s = icon_button("🔊", "Pronounce")
            s.clicked.connect(lambda: self.speakClicked.emit(word))
            row.addWidget(s)
        row.addStretch(1)
        if self.closable:
            x = icon_button("✕", "Close (Esc)")
            x.clicked.connect(self.closeClicked.emit)
            row.addWidget(x)
        self.lay.addLayout(row)

    def show_loading(self, word, can_back=False, note="Looking up…"):
        clear_layout(self.lay)
        self._header(word or "…", can_back=can_back, speak=bool(word))
        self.lay.addWidget(wrap(note, "muted"))
        self.changed.emit()

    def show_message(self, title, message):
        clear_layout(self.lay)
        self._header(title, speak=False)
        self.lay.addWidget(wrap(message, "muted"))
        self.changed.emit()

    def show_result(self, word, ctx, res, replace_mode=False, can_back=False, chips=None, source=""):
        clear_layout(self.lay)
        t = self.t
        if res.get("error") or res.get("notFound") or not res.get("best"):
            self._header(word, can_back=can_back)
            msg = res.get("error") if res.get("error") and not res.get("notFound") else f"No dictionary meaning found for “{word}”."
            self.lay.addWidget(wrap(msg, "muted"))
            syns = chips if chips is not None else res.get("synonyms") or []
            if syns:
                self.lay.addWidget(section("Similar words"))
                self._chips(syns)
            self.changed.emit()
            return
        self._header(word, res.get("phonetic", ""), can_back)
        tags = QHBoxLayout()
        tags.setSpacing(6)
        if res.get("pos"):
            tags.addWidget(tag(res["pos"]))
        base = res.get("baseForm") or res.get("lemma")
        if base and base != word.lower():
            tags.addWidget(QLabel(f"from “{esc(base)}”", objectName="muted"))
        if res.get("ai"):
            lab = tag("AI", ai=True)
            lab.setToolTip(f"Meaning checked by {res.get('aiBy') or 'AI'} (optional)")
            tags.addWidget(lab)
        tags.addStretch(1)
        self.lay.addLayout(tags)
        self.lay.addSpacing(4)
        self.lay.addWidget(section("Meaning in this sentence" if ctx and ctx.get("sentence") else "Meaning"))
        self.lay.addWidget(wrap(res["best"]["def"], "best"))
        if res["best"].get("example"):
            self.lay.addWidget(wrap(f"“{res['best']['example']}”", "ex"))
        if ctx and ctx.get("sentence"):
            self.lay.addWidget(wrap(highlight(ctx["sentence"], word, t), "sent", rich=True))
        syns = chips if chips is not None else res.get("synonyms") or []
        if syns:
            self.lay.addSpacing(4)
            self.lay.addWidget(section("Synonyms", "click to replace" if replace_mode else "click to see meaning"))
            self._chips(syns)
        others = res.get("others") or []
        if others:
            box = QWidget()
            bl = QVBoxLayout(box)
            bl.setContentsMargins(0, 2, 0, 0)
            bl.setSpacing(4)
            for o in others:
                lab = wrap(f"<b style='color:{t['accent']};font-size:11px'>{esc(o['pos']).upper()}</b>&nbsp; {esc(o['def'])}" if o.get('pos') else esc(o['def']), "muted", rich=True)
                bl.addWidget(lab)
            box.setVisible(False)
            toggle = QPushButton(f"▸  Other meanings ({len(others)})", objectName="link")
            toggle.setCursor(Qt.PointingHandCursor)
            toggle.setFocusPolicy(Qt.NoFocus)

            def flip():
                box.setVisible(not box.isVisible())
                toggle.setText(("▾" if box.isVisible() else "▸") + f"  Other meanings ({len(others)})")
                self.changed.emit()
            toggle.clicked.connect(flip)
            self.lay.addSpacing(2)
            self.lay.addWidget(toggle)
            self.lay.addWidget(box)
        foot = []
        if res.get("aiPending"):
            foot.append(f"Checking with {res['aiPending'] if isinstance(res['aiPending'], str) else 'AI'}…")
        if res.get("aiError"):
            foot.append(res["aiError"])
        if source == "ocr":
            foot.append("Read from the screen image")
        if foot:
            self.lay.addWidget(wrap(" · ".join(foot), "hint"))
        self.changed.emit()

    def _chips(self, words):
        holder = QWidget()
        fl = FlowLayout(holder)
        for w in words:
            fl.addWidget(chip(w, self.chipClicked.emit))
        self.lay.addWidget(holder)


class Card(Popup):
    def __init__(self):
        super().__init__(360)
        self.view = WordView(self.t)
        self.body.addWidget(self.view)
        self.view.closeClicked.connect(self.close_popup)
        self.view.changed.connect(lambda: QTimer.singleShot(0, self.relayout))


# ------------------------------------------------------------------ "words in this sentence" panel

class SentencePanel(Popup):
    wordClicked = Signal(int)
    chipClicked = Signal(int, str)

    def __init__(self):
        super().__init__(420)
        self.rows = {}

    def start(self, title, sentence, words, replace_mode):
        clear_layout(self.body)
        self.rows = {}
        head = QHBoxLayout()
        head.addWidget(QLabel(esc(title), objectName="wordsm"))
        head.addStretch(1)
        x = icon_button("✕", "Close (Esc)")
        x.clicked.connect(self.close_popup)
        head.addWidget(x)
        self.body.addLayout(head)
        if sentence:
            self.body.addWidget(wrap(sentence if len(sentence) < 300 else sentence[:300] + "…", "sent"))
        self.list = QVBoxLayout()
        self.list.setSpacing(2)
        self.body.addLayout(self.list)
        self.empty = wrap("All the words here are everyday words — nothing tricky! Alt + click any word to see its meaning anyway.", "muted")
        self.empty.setVisible(not words)
        self.body.addWidget(self.empty)
        for i, w in enumerate(words):
            row = QWidget()
            rl = QVBoxLayout(row)
            rl.setContentsMargins(0, 6, 0, 6)
            rl.setSpacing(3)
            top = QHBoxLayout()
            wb = QPushButton(w, objectName="wordlink")
            wb.setCursor(Qt.PointingHandCursor)
            wb.setFocusPolicy(Qt.NoFocus)
            wb.clicked.connect(lambda _=False, i=i: self.wordClicked.emit(i))
            top.addWidget(wb)
            top.addStretch(1)
            rl.addLayout(top)
            meaning = wrap("Looking up…", "muted")
            rl.addWidget(meaning)
            chips_holder = QWidget()
            fl = FlowLayout(chips_holder)
            rl.addWidget(chips_holder)
            self.list.addWidget(row)
            self.rows[i] = dict(row=row, top=top, meaning=meaning, chips=fl)
        if words and replace_mode:
            self.body.addWidget(wrap("Click a synonym to swap it into your text.", "hint"))
        self.relayout()

    def fill(self, i, res, syns):
        r = self.rows.get(i)
        if not r:
            return
        if res.get("pos"):
            r["top"].insertWidget(1, tag(res["pos"]))
        if res.get("best"):
            r["meaning"].setObjectName("")
            r["meaning"].setText(res["best"]["def"])
            r["meaning"].setStyleSheet(f"color:{self.t['fg']};font-size:13px;")
        else:
            r["meaning"].setText("No meaning found.")
        for s in syns:
            r["chips"].addWidget(chip(s, lambda w, i=i: self.chipClicked.emit(i, w)))
        QTimer.singleShot(0, self.relayout)

    def drop(self, i):
        r = self.rows.pop(i, None)
        if r:
            r["row"].setVisible(False)
        if not self.rows:
            self.empty.setVisible(True)
        QTimer.singleShot(0, self.relayout)


# ------------------------------------------------------------------ typing hint

class Hint(Popup):
    wordClicked = Signal()
    chipClicked = Signal(str)
    allClicked = Signal()

    def __init__(self):
        super().__init__(430)
        self.body.setContentsMargins(12, 8, 8, 8)
        self.timer = QTimer(self, singleShot=True, timeout=self.close_popup)

    def show_hint(self, word, meaning, syns, anchor):
        clear_layout(self.body)
        top = QHBoxLayout()
        top.setSpacing(8)
        wb = QPushButton(word, objectName="wordlink")
        wb.setCursor(Qt.PointingHandCursor)
        wb.setFocusPolicy(Qt.NoFocus)
        wb.setToolTip("See full meaning")
        wb.clicked.connect(self.wordClicked.emit)
        top.addWidget(wb)
        m = QLabel(objectName="muted")
        m.setText(m.fontMetrics().elidedText(meaning, Qt.ElideRight, 210))
        m.setToolTip(meaning)
        top.addWidget(m, 1)
        x = icon_button("✕", "Dismiss")
        x.clicked.connect(self.close_popup)
        top.addWidget(x)
        self.body.addLayout(top)
        holder = QWidget()
        fl = FlowLayout(holder)
        for s in syns:
            fl.addWidget(chip(s, self.chipClicked.emit))
        more = QPushButton("All words in this sentence ›", objectName="link")
        more.setCursor(Qt.PointingHandCursor)
        more.setFocusPolicy(Qt.NoFocus)
        more.clicked.connect(self.allClicked.emit)
        fl.addWidget(more)
        self.body.addWidget(holder)
        self.show_at(anchor)
        self.timer.start(10000)


# ------------------------------------------------------------------ home window

class HomeWindow(QWidget):
    searchRequested = Signal(str)
    settingChanged = Signal(str, object)
    saveKey = Signal(str, str, str)  # provider, key, model
    pauseToggled = Signal(bool)

    def __init__(self, settings, history):
        super().__init__()
        self.t = theme()
        t = self.t
        self.setWindowTitle("Synomeans")
        self.setWindowIcon(app_icon())
        self.resize(500, 760)
        self.setStyleSheet(stylesheet(t) + f"""
            HomeWindow, #scrollbody {{ background: {t['window']}; }}
            QScrollArea {{ border: none; background: {t['window']}; }}
            #hero {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #0f766e, stop:1 #14b8a6); border-radius: 0; }}
            #hero QLabel {{ color: white; }}
            #card {{ background: {t['bg']}; border: 1px solid {t['border']}; border-radius: 12px; }}
            #h2 {{ color: {t['faint']}; font-size: 11px; font-weight: 700; letter-spacing: 1px; }}
            #opt {{ font-size: 13.5px; font-weight: 600; color: {t['strong']}; }}
            #optsub {{ font-size: 12px; color: {t['muted']}; }}
            #try {{ background: {t['bg']}; border: 2px dashed {t['accent2']}; border-radius: 12px; padding: 14px;
                    font-size: 18px; color: {t['strong']}; font-family: Georgia, serif; }}
            QLineEdit {{ background: {t['input']}; border: 1px solid {t['border']}; border-radius: 10px; padding: 9px 12px;
                         font-size: 14px; color: {t['strong']}; }}
            QLineEdit:focus {{ border-color: {t['accent2']}; }}
            QPushButton#primary {{ background: #0f766e; color: white; border: none; border-radius: 10px; padding: 9px 16px;
                                   font-weight: 600; font-size: 13.5px; }}
            QPushButton#primary:hover {{ background: #115e59; }}
            QPushButton#secondary {{ background: transparent; color: {t['fg']}; border: 1px solid {t['border']};
                                     border-radius: 10px; padding: 8px 14px; font-size: 13px; }}
            QComboBox {{ background: {t['input']}; border: 1px solid {t['border']}; border-radius: 8px; padding: 6px 9px;
                         color: {t['strong']}; }}
            #steps {{ font-size: 12.5px; color: {t['fg']}; }}
            #keyok {{ font-size: 12px; color: {t['accent']}; }}
            #keybad {{ font-size: 12px; color: #dc2626; }}
            QCheckBox#toggle::indicator {{ width: 40px; height: 22px; }}
            QCheckBox#toggle::indicator:unchecked {{ image: url({(ASSETS / 'toggle_off.png').as_posix()}); }}
            QCheckBox#toggle::indicator:checked {{ image: url({(ASSETS / 'toggle_on.png').as_posix()}); }}
        """)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # hero
        hero = QFrame(objectName="hero")
        hl = QHBoxLayout(hero)
        hl.setContentsMargins(20, 16, 20, 16)
        logo = QLabel()
        logo.setPixmap(QPixmap(str(ASSETS / "icon.png")).scaled(40, 40, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        hl.addWidget(logo)
        tl = QVBoxLayout()
        tl.setSpacing(0)
        title = QLabel("Synomeans")
        title.setStyleSheet("font-size: 20px; font-weight: 700; color: white;")
        sub = QLabel("Meanings & synonyms, in every app")
        sub.setStyleSheet("font-size: 12.5px; color: rgba(255,255,255,0.85);")
        tl.addWidget(title)
        tl.addWidget(sub)
        hl.addLayout(tl, 1)
        self.pause = QCheckBox(objectName="toggle")
        self.pause.setToolTip("Turn Synomeans on or off")
        self.pause.setChecked(True)
        self.pause.toggled.connect(lambda on: self.pauseToggled.emit(not on))
        hl.addWidget(self.pause)
        root.addWidget(hero)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget(objectName="scrollbody")
        scroll.setWidget(body)
        root.addWidget(scroll, 1)
        bl = QVBoxLayout(body)
        bl.setContentsMargins(20, 16, 20, 20)
        bl.setSpacing(10)

        # search
        srow = QHBoxLayout()
        self.search = QLineEdit(placeholderText="Look up any word…")
        self.search.returnPressed.connect(lambda: self.searchRequested.emit(self.search.text()))
        go = QPushButton("Look up", objectName="primary")
        go.setCursor(Qt.PointingHandCursor)
        go.clicked.connect(lambda: self.searchRequested.emit(self.search.text()))
        srow.addWidget(self.search, 1)
        srow.addWidget(go)
        bl.addLayout(srow)
        self.result_card = QFrame(objectName="card")
        rl = QVBoxLayout(self.result_card)
        rl.setContentsMargins(14, 10, 14, 12)
        self.result = WordView(t, closable=False)
        rl.addWidget(self.result)
        self.result_card.setVisible(False)
        bl.addWidget(self.result_card)

        # try it
        bl.addSpacing(6)
        bl.addWidget(QLabel("TRY IT NOW", objectName="h2"))
        tr = QLabel("Hold <b>Alt</b> and click a word:", objectName="optsub")
        bl.addWidget(tr)
        sample = QLabel("The view from the summit was breathtaking, and the silence felt almost ethereal.", objectName="try")
        sample.setWordWrap(True)
        bl.addWidget(sample)

        # how to use / toggles
        bl.addSpacing(6)
        bl.addWidget(QLabel("HOW TO USE", objectName="h2"))
        opts = QFrame(objectName="card")
        ol = QVBoxLayout(opts)
        ol.setContentsMargins(14, 6, 14, 6)
        self.toggles = {}
        for key, name, subtext in [
            ("alt_click", "Alt + click any word", "Meaning in that sentence + synonyms, in any app"),
            ("double_ctrl", "Tap Ctrl twice", "Explains selected words or phrases (“give up”), or the word under the mouse"),
            ("typing", "Synonym hints while typing", "WhatsApp, email, Word… click a synonym to swap it in"),
            ("ocr", "Read text in images & videos", "Uses Windows' built-in text recognition"),
        ]:
            row = QHBoxLayout()
            txt = QVBoxLayout()
            txt.setSpacing(0)
            txt.addWidget(QLabel(name, objectName="opt"))
            txt.addWidget(QLabel(subtext, objectName="optsub"))
            row.addLayout(txt, 1)
            cb = QCheckBox(objectName="toggle")
            cb.setChecked(bool(settings[key]))
            cb.toggled.connect(lambda v, k=key: self.settingChanged.emit(k, v))
            row.addWidget(cb)
            self.toggles[key] = cb
            w = QWidget()
            w.setLayout(row)
            row.setContentsMargins(0, 8, 0, 8)
            ol.addWidget(w)
        bl.addWidget(opts)

        # recent words
        bl.addSpacing(6)
        bl.addWidget(QLabel("RECENT WORDS", objectName="h2"))
        self.recent_holder = QWidget()
        self.recent = FlowLayout(self.recent_holder)
        bl.addWidget(self.recent_holder)
        self.recent_empty = QLabel("Words you look up will appear here.", objectName="optsub")
        bl.addWidget(self.recent_empty)
        self.set_history(history)

        # optional AI
        bl.addSpacing(6)
        bl.addWidget(QLabel("OPTIONAL: SMARTER MEANINGS WITH AI (GROQ, CLAUDE OR GROK)", objectName="h2"))
        aic = QFrame(objectName="card")
        al = QVBoxLayout(aic)
        al.setContentsMargins(14, 12, 14, 12)
        al.setSpacing(8)
        al.addWidget(wrap("Not needed: Synomeans works fully without it. If you add your own API key for Groq "
                          "(free tier), Claude (Anthropic) or Grok (xAI), every Alt + click and every selected phrase is also checked by "
                          "the AI, which reads the whole sentence. It gets idioms, slang, brand-new words and the "
                          "trickiest meanings right. You see the dictionary meaning at once, and the AI's answer "
                          "replaces it a moment later (marked AI). Typing hints stay free and offline. Groq has a free plan "
                          "with daily limits; Claude and Grok are paid by the look-up (a fraction of a cent each).",
                          "optsub"))
        self._settings = settings
        self.provider = QComboBox()
        for pid, info in AI.PROVIDERS.items():
            self.provider.addItem(info["label"], pid)
        self.provider.setCurrentIndex(max(0, self.provider.findData(settings["ai_provider"])))
        al.addWidget(self.provider)
        self.steps = wrap("", "steps", rich=True)
        self.steps.setOpenExternalLinks(True)
        self.steps.setTextInteractionFlags(Qt.TextBrowserInteraction)
        al.addWidget(self.steps)
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.Password)
        al.addWidget(self.key)
        self.model = QComboBox()
        al.addWidget(self.model)
        krow = QHBoxLayout()
        save = QPushButton("Save", objectName="primary")
        save.setCursor(Qt.PointingHandCursor)
        save.clicked.connect(lambda: self.saveKey.emit(self.provider.currentData(), self.key.text(),
                                                       self.model.currentData()))
        clear = QPushButton("Remove key", objectName="secondary")
        clear.setCursor(Qt.PointingHandCursor)
        clear.clicked.connect(lambda: (self.key.clear(), self.saveKey.emit(self.provider.currentData(), "",
                                                                          self.model.currentData())))
        krow.addWidget(save)
        krow.addWidget(clear)
        krow.addStretch(1)
        al.addLayout(krow)
        prov, key, _ = settings.ai
        self.key_status = wrap(f"AI is on ({AI.provider_name(prov)})." if key else "AI is off (no key added).", "keyok")
        al.addWidget(self.key_status)
        self.privacy_ai = wrap("", "optsub")
        al.addWidget(self.privacy_ai)
        self.provider.currentIndexChanged.connect(lambda _: self._show_provider())
        self._show_provider()
        bl.addWidget(aic)

        # general
        bl.addSpacing(6)
        startup = QCheckBox("  Start Synomeans when Windows starts")
        startup.setChecked(bool(settings["start_with_windows"]))
        startup.toggled.connect(lambda v: self.settingChanged.emit("start_with_windows", v))
        bl.addWidget(startup)
        bl.addWidget(wrap("Privacy: words are looked up on this PC. Only a word missing from the built-in dictionary "
                          "(slang, brand-new words) is sent, with its sentence, to the free online dictionaries "
                          "dictionaryapi.dev and Datamuse (and to the AI you chose, if you added an API key). Nothing you type is recorded. "
                          "Password boxes are always ignored.", "optsub"))
        bl.addStretch(1)

    def _show_provider(self):
        """Fill in the steps, key and models for the AI chosen in the list (Claude or Grok)."""
        pid = self.provider.currentData()
        info = AI.PROVIDERS[pid]
        self.steps.setText(info["steps"])
        self.key.setPlaceholderText(info["placeholder"])
        self.key.setText(self._settings.get_key(pid))
        self.model.clear()
        for label, mid in info["models"]:
            self.model.addItem(label, mid)
        self.model.setCurrentIndex(max(0, self.model.findData(self._settings.get_model(pid))))
        company = {"claude": "Anthropic", "grok": "xAI", "groq": "Groq"}[pid]
        self.privacy_ai.setText(f"Your key is encrypted with your Windows account and only ever sent to {company}. "
                                f"With AI on, the word and its sentence are sent to {info['name']}.")

    def select_provider(self, provider):
        self.provider.setCurrentIndex(max(0, self.provider.findData(provider)))

    def set_key_status(self, text, error=False):
        self.key_status.setObjectName("keybad" if error else "keyok")
        self.key_status.setText(text)
        self.key_status.style().unpolish(self.key_status)
        self.key_status.style().polish(self.key_status)

    def set_history(self, history):
        clear_layout(self.recent)
        for h in history[:24]:
            b = chip(h["word"], lambda w: (self.search.setText(w), self.searchRequested.emit(w)))
            b.setToolTip(h.get("def", ""))
            self.recent.addWidget(b)
        self.recent_empty.setVisible(not history)
        self.recent_holder.setVisible(bool(history))

    def bring_to_front(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()
