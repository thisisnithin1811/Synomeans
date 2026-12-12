"""Read words from any app on screen.

1. UI Automation (the accessibility API screen readers use): exact word + its sentence, and
   whether it sits in an editable text box. Works in Edge/Chrome, WhatsApp, Word, Outlook,
   Notepad, Teams, most modern apps.
2. OCR fallback (Windows' built-in OCR engine): for images, videos, games, scanned PDFs and
   apps that don't expose their text.

All UI Automation work runs on one background COM thread.
"""
from __future__ import annotations

import ctypes
import json
import os
import re
import subprocess
import tempfile
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path

import comtypes
import comtypes.client

from . import winutil
from .dictionary import WORD_RE, ctx_for, sentence_around

UIA = comtypes.client.GetModule("UIAutomationCore.dll")
TEXT_PATTERN = UIA.UIA_TextPatternId
TEXT_PATTERN2 = UIA.UIA_TextPattern2Id
IS_READONLY_ATTR = UIA.UIA_IsReadOnlyAttributeId
EDIT, DOCUMENT = UIA.UIA_EditControlTypeId, UIA.UIA_DocumentControlTypeId
START, END = UIA.TextPatternRangeEndpoint_Start, UIA.TextPatternRangeEndpoint_End
CHAR, WORD = UIA.TextUnit_Character, UIA.TextUnit_Word

SINGLE_WORD = re.compile(r"^[A-Za-z][A-Za-z'’-]{0,40}$")
MY_PID = os.getpid()


def _clean(word: str) -> tuple[str, int, int]:
    """Strip spaces/punctuation around a word. Returns (word, chars cut at start, chars cut at end)."""
    s, e = 0, len(word)
    while s < e and not word[s].isalpha():
        s += 1
    while e > s and not word[e - 1].isalpha():
        e -= 1
    return word[s:e], s, len(word) - e


class Hit(dict):
    """word, ctx, rect (l,t,r,b physical px), editable, source; plus private handles for replacing."""


class ScreenText:
    def __init__(self):
        self._com = ThreadPoolExecutor(max_workers=1, thread_name_prefix="uia", initializer=self._init_com)
        self._uia = None
        self._ocr = OcrHelper()

    def _init_com(self):
        comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
        self._uia = comtypes.client.CreateObject(UIA.CUIAutomation8, interface=UIA.IUIAutomation)

    def submit(self, fn, *args) -> Future:
        return self._com.submit(fn, *args)

    def warm_up(self):
        self._com.submit(lambda: None)
        self._ocr.start()

    # ------------------------------------------------------------ UIA helpers
    def _text_pattern(self, el, levels=10):
        walker = self._uia.ControlViewWalker
        e = el
        for _ in range(levels):
            if not e:
                return None, None
            try:
                p = e.GetCurrentPattern(TEXT_PATTERN)
                if p:
                    return e, p.QueryInterface(UIA.IUIAutomationTextPattern)
            except comtypes.COMError:
                pass
            try:
                e = walker.GetParentElement(e)
            except comtypes.COMError:
                return None, None
        return None, None

    @staticmethod
    def _rects(rng):
        try:
            r = rng.GetBoundingRectangles()
        except comtypes.COMError:
            return []
        return [(r[i], r[i + 1], r[i] + r[i + 2], r[i + 1] + r[i + 3]) for i in range(0, len(r) - 3, 4)] if r else []

    @staticmethod
    def _editable(el, rng) -> bool:
        try:
            if el.CurrentIsPassword:
                return False
        except comtypes.COMError:
            pass
        try:
            ro = rng.GetAttributeValue(IS_READONLY_ATTR)
            if ro is False:
                return True
            if ro is True:
                return False
        except comtypes.COMError:
            pass
        try:
            return el.CurrentControlType == EDIT
        except comtypes.COMError:
            return False

    def _context(self, word_rng, max_chars=300):
        """Text around a range, and the offset of the range inside it."""
        try:
            around = word_rng.Clone()
            around.MoveEndpointByUnit(START, CHAR, -max_chars)
            around.MoveEndpointByUnit(END, CHAR, max_chars)
            text = around.GetText(max_chars * 3)
            pre = around.Clone()
            pre.MoveEndpointByRange(END, word_rng, START)
            return text, len(pre.GetText(max_chars * 3))
        except comtypes.COMError:
            return word_rng.GetText(100), 0

    @staticmethod
    def _shrink(rng, cut_start, cut_end):
        r = rng.Clone()
        if cut_start:
            r.MoveEndpointByUnit(START, CHAR, cut_start)
        if cut_end:
            r.MoveEndpointByUnit(END, CHAR, -cut_end)
        return r

    def _is_mine(self, el) -> bool:
        try:
            return el.CurrentProcessId == MY_PID
        except comtypes.COMError:
            return False

    # ------------------------------------------------------------ word under the mouse
    def word_at(self, x: int, y: int, allow_ocr: bool = True):
        hit = None
        try:
            hit = self._uia_word_at(x, y)
        except comtypes.COMError:
            hit = None
        if hit is None and allow_ocr:
            hit = self._ocr_word_at(x, y)
        return hit

    def _uia_word_at(self, x, y):
        pt = ctypes.wintypes.POINT(int(x), int(y))
        el = self._uia.ElementFromPoint(pt)
        if not el:
            return None
        holder, tp = self._text_pattern(el)
        if not tp:
            return None
        rng = tp.RangeFromPoint(pt)
        wr = rng.Clone()
        wr.ExpandToEnclosingUnit(WORD)
        raw = wr.GetText(80) or ""
        word, cs, ce = _clean(raw)
        if not SINGLE_WORD.match(word):
            return None
        wr = self._shrink(wr, cs, ce)
        rects = self._rects(wr)
        if rects:
            # RangeFromPoint snaps to the nearest text; make sure the mouse is really on the word
            if not any(l - 4 <= x <= r + 4 and t - 4 <= y <= b + 4 for l, t, r, b in rects):
                return None
            rect = tuple(int(v) for v in rects[0])
        else:
            rect = (x - 10, y - 12, x + 10, y + 10)
        text, off = self._context(wr)
        sentence, start = sentence_around(text, off)
        return Hit(word=word, ctx=ctx_for(sentence, off - start), rect=rect,
                   editable=self._editable(holder, wr) and not self._is_mine(holder), source="uia", _range=wr)

    # ------------------------------------------------------------ OCR fallback
    def _ocr_word_at(self, x, y):
        l, t, r, b = winutil.work_area(x, y)
        box = (max(l, x - 450), max(t, y - 70), min(r, x + 450), min(b, y + 70))
        words = self._ocr.read_region(box)
        if not words:
            return None
        best, bd = None, 1e9
        for w in words:
            wl, wt_, wr_, wb = w["rect"]
            dx = 0 if wl <= x <= wr_ else min(abs(x - wl), abs(x - wr_))
            dy = 0 if wt_ <= y <= wb else min(abs(y - wt_), abs(y - wb))
            d = dx + dy * 2
            if d < bd:
                best, bd = w, d
        if not best or bd > 10:
            return None
        word, _, _ = _clean(best["text"])
        if not SINGLE_WORD.match(word):
            return None
        # rebuild the text of this line and the lines around it
        lines: dict = {}
        for w in words:
            lines.setdefault(w["line"], []).append(w)
        ln = best["line"]
        parts, off = [], 0
        for k in (ln - 1, ln, ln + 1):
            for w in lines.get(k, []):
                if w is best:
                    off = len(" ".join(parts)) + (1 if parts else 0)
                parts.append(w["text"])
        text = " ".join(parts)
        sentence, start = sentence_around(text, off)
        return Hit(word=word, ctx=ctx_for(sentence, off - start), rect=tuple(int(v) for v in best["rect"]),
                   editable=False, source="ocr")

    # ------------------------------------------------------------ selection
    def selection(self):
        try:
            fe = self._uia.GetFocusedElement()
            holder, tp = self._text_pattern(fe, levels=4)
            if not tp:
                return None
            arr = tp.GetSelection()
            parts, rect, ctx = [], None, {}
            for i in range(arr.Length):
                r = arr.GetElement(i)
                parts.append(r.GetText(4000))
                rs = self._rects(r)
                if rs and rect is None:
                    rect = tuple(int(v) for v in rs[-1])
                if i == 0 and len(parts[0] or "") <= 80:
                    # the sentence around a short selection, so a phrase is explained as used there
                    text0, off = self._context(r)
                    sentence, start = sentence_around(text0, off)
                    ctx = ctx_for(sentence, off - start)
            text = " ".join(p for p in parts if p).strip()
            return {"text": text, "rect": rect, "ctx": ctx} if text else None
        except comtypes.COMError:
            return None

    # ------------------------------------------------------------ typing assistant
    def caret_word(self):
        """The word just typed in the focused text box (never in password boxes)."""
        try:
            fe = self._uia.GetFocusedElement()
            if not fe or self._is_mine(fe) or fe.CurrentIsPassword:
                return None
            holder, tp = self._text_pattern(fe, levels=3)
            if not tp:
                return None
            caret = None
            try:
                tp2 = holder.GetCurrentPattern(TEXT_PATTERN2).QueryInterface(UIA.IUIAutomationTextPattern2)
                res = tp2.GetCaretRange()
                caret = res[-1] if isinstance(res, tuple) else res
            except (comtypes.COMError, AttributeError, ValueError):
                caret = None
            if not caret:
                sel = tp.GetSelection()
                if not sel or sel.Length == 0:
                    return None
                caret = sel.GetElement(0)
            c = caret.Clone()
            c.MoveEndpointByRange(START, c, END)  # collapse to the caret
            before = c.Clone()
            before.MoveEndpointByUnit(START, CHAR, -300)
            btext = before.GetText(600) or ""
            after = c.Clone()
            after.MoveEndpointByUnit(END, CHAR, 150)
            atext = after.GetText(300) or ""
            m = re.search(r"([A-Za-z][A-Za-z'’-]*[A-Za-z])([^A-Za-z\n]{1,3})$", btext)
            if not m:
                return None
            word, trailing = m.group(1), m.group(2)
            wr = c.Clone()
            wr.MoveEndpointByUnit(START, CHAR, -(len(word) + len(trailing)))
            wr.MoveEndpointByUnit(END, CHAR, -len(trailing))
            if (wr.GetText(80) or "") != word or not self._editable(holder, wr):
                return None
            text = btext + atext
            off = len(btext) - len(trailing) - len(word)
            sentence, start = sentence_around(text, off)
            rects = self._rects(wr)
            if rects:
                rect = tuple(int(v) for v in rects[0])
            else:
                br = fe.CurrentBoundingRectangle
                rect = (br.left, br.bottom - 30, br.left + 30, br.bottom)
            return Hit(word=word, ctx=ctx_for(sentence, off - start), rect=rect, editable=True, source="uia",
                       trailing=len(trailing), sentence=sentence, _range=wr, _caret=c, _holder=holder)
        except comtypes.COMError:
            return None

    def range_for_word(self, hit, word: str):
        """A range for another word in the same sentence (for the 'words in this sentence' panel)."""
        try:
            back = hit["_caret"].Clone()
            back.MoveEndpointByUnit(START, CHAR, -400)
            found = back.FindText(word, True, False)  # search backwards from the caret
            return found
        except (comtypes.COMError, KeyError):
            return None

    # ------------------------------------------------------------ replacing a word
    def replace(self, rng, rect, new_text: str, then_right: int = 0) -> bool:
        winutil.release_modifiers()
        ok = False
        if rng is not None:
            try:
                rng.Select()
                ok = True
            except comtypes.COMError:
                ok = False
        if not ok and rect:
            l, t, r, b = rect
            winutil.double_click_at((l + r) // 2, (t + b) // 2)
            ok = True
        if not ok:
            return False
        time.sleep(0.04)
        winutil.type_text(new_text)
        if then_right:
            time.sleep(0.02)
            winutil.tap_key(winutil.VK_RIGHT, then_right)
        return True


# ---------------------------------------------------------------- OCR helper process

class OcrHelper:
    """Keeps one hidden PowerShell process running Windows' OCR engine (~0.3 s per read)."""

    def __init__(self):
        self._proc = None
        self._lock = threading.Lock()
        self._tmp = Path(tempfile.gettempdir()) / "synomeans_ocr.png"

    def start(self):
        with self._lock:
            self._ensure()

    def _ensure(self):
        if self._proc and self._proc.poll() is None:
            return
        script = Path(__file__).with_name("ocr_helper.ps1")
        self._proc = subprocess.Popen(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(script)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, encoding="utf-8", creationflags=0x08000000,  # no console window
        )

    def read_region(self, box):
        """OCR a physical-pixel box of the screen. Returns words with screen rects and line numbers."""
        try:
            from PIL import ImageGrab
            img = ImageGrab.grab(bbox=box, all_screens=True)
            scale = 2  # small UI text reads far better when enlarged
            img = img.resize((img.width * scale, img.height * scale))
            img.save(self._tmp)
            with self._lock:
                self._ensure()
                self._proc.stdin.write(str(self._tmp) + "\n")
                self._proc.stdin.flush()
                line = self._proc.stdout.readline()
            data = json.loads(line or "{}")
        except Exception:
            return []
        words = []
        for n, ln in enumerate(data.get("lines", [])):
            ws = ln.get("words", [])
            if isinstance(ws, dict):
                ws = [ws]
            for w in ws:
                x0 = box[0] + w["x"] / scale
                y0 = box[1] + w["y"] / scale
                words.append({"text": w["t"], "line": n,
                              "rect": (x0, y0, x0 + w["w"] / scale, y0 + w["h"] / scale)})
        return words

    def stop(self):
        if self._proc and self._proc.poll() is None:
            try:
                self._proc.stdin.write("quit\n")
                self._proc.stdin.flush()
            except Exception:
                pass
            self._proc.terminate()
