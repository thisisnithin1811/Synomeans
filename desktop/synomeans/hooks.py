"""System-wide mouse & keyboard hooks.

Triggers:
  * Alt + left click        -> look up the word under the mouse (the click is swallowed, so the app
                               under it doesn't follow links / move the cursor)
  * Ctrl tapped twice       -> look up what's selected, or the word under the mouse
  * a word boundary typed   -> (typing assistant) check the word just typed

Privacy: no keystrokes are stored. The keyboard hook only notes *that* a word boundary
(space, Enter, punctuation) was typed; the word itself is read later from the text box.
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import threading
import time

from . import winutil

user32 = winutil.user32
LRESULT = ctypes.c_ssize_t
HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wt.WPARAM, wt.LPARAM)
user32.SetWindowsHookExW.restype = wt.HHOOK
user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wt.HINSTANCE, wt.DWORD]
user32.CallNextHookEx.restype = LRESULT
user32.CallNextHookEx.argtypes = [wt.HHOOK, ctypes.c_int, wt.WPARAM, wt.LPARAM]
user32.UnhookWindowsHookEx.argtypes = [wt.HHOOK]
user32.PostThreadMessageW.argtypes = [wt.DWORD, wt.UINT, wt.WPARAM, wt.LPARAM]

WH_KEYBOARD_LL, WH_MOUSE_LL = 13, 14
WM_KEYDOWN, WM_KEYUP, WM_SYSKEYDOWN, WM_SYSKEYUP = 0x100, 0x101, 0x104, 0x105
WM_LBUTTONDOWN, WM_LBUTTONUP, WM_RBUTTONDOWN, WM_MBUTTONDOWN = 0x201, 0x202, 0x204, 0x207
WM_QUIT = 0x12
LLKHF_INJECTED, LLMHF_INJECTED = 0x10, 0x1

VK_LCONTROL, VK_RCONTROL, VK_CONTROL = 0xA2, 0xA3, 0x11
VK_ESCAPE = 0x1B
MODIFIERS = {0x10, 0x11, 0x12, 0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5, 0x5B, 0x5C, 0x14}
# keys that end a word: space, enter, tab and , . ; ! ? (OEM keys on US/UK layouts)
BOUNDARY = {0x20, 0x0D, 0x09, 0xBC, 0xBE, 0xBA, 0xBF}


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", wt.DWORD), ("scanCode", wt.DWORD), ("flags", wt.DWORD), ("time", wt.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("pt", wt.POINT), ("mouseData", wt.DWORD), ("flags", wt.DWORD), ("time", wt.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]


class Hooks:
    """Callbacks are called on the hook thread; keep them tiny (emit a Qt signal)."""

    def __init__(self):
        self.on_alt_click = None      # (x, y)
        self.on_double_ctrl = None    # (x, y)
        self.on_mouse_down = None     # (x, y)  every real click, for closing popups
        self.on_word_typed = None     # ()      a word boundary was typed
        self.on_key_typed = None      # ()      any other text key typed
        self.on_escape = None         # ()
        self.alt_click_enabled = True
        self.double_ctrl_enabled = True
        self.paused = False
        self._swallow_up = False
        self._ctrl_down_at = 0.0
        self._ctrl_dirty = False
        self._last_tap = 0.0
        self._thread = None
        self._tid = 0
        self._procs = []

    # --------------------------------------------------------------- mouse
    def _mouse(self, n_code, w_param, l_param):
        if n_code == 0:
            info = ctypes.cast(l_param, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
            injected = info.dwExtraInfo == winutil.OUR_TAG  # our own synthetic clicks
            x, y = info.pt.x, info.pt.y
            if w_param == WM_LBUTTONUP and self._swallow_up:
                self._swallow_up = False
                return 1
            if not injected and w_param in (WM_LBUTTONDOWN, WM_RBUTTONDOWN, WM_MBUTTONDOWN):
                self._ctrl_dirty = True
                if (w_param == WM_LBUTTONDOWN and self.alt_click_enabled and not self.paused
                        and winutil.key_down(winutil.VK_MENU) and not winutil.key_down(VK_CONTROL)):
                    self._swallow_up = True
                    # Alt+click is ours: the app never sees it, and the menu bar must not open on Alt release
                    threading.Thread(target=winutil.tap_mask_key, daemon=True).start()
                    self._fire(self.on_alt_click, x, y)
                    return 1
                self._fire(self.on_mouse_down, x, y)
        return user32.CallNextHookEx(None, n_code, w_param, l_param)

    # --------------------------------------------------------------- keyboard
    def _keyboard(self, n_code, w_param, l_param):
        if n_code == 0:
            info = ctypes.cast(l_param, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
            vk = info.vkCode
            if info.dwExtraInfo != winutil.OUR_TAG and not self.paused:
                down = w_param in (WM_KEYDOWN, WM_SYSKEYDOWN)
                up = w_param in (WM_KEYUP, WM_SYSKEYUP)
                is_ctrl = vk in (VK_LCONTROL, VK_RCONTROL, VK_CONTROL)
                if is_ctrl and down:
                    if not self._ctrl_down_at:  # ignore auto-repeat
                        self._ctrl_down_at = time.monotonic()
                        self._ctrl_dirty = False
                elif is_ctrl and up:
                    now = time.monotonic()
                    clean_tap = self._ctrl_down_at and not self._ctrl_dirty and now - self._ctrl_down_at < 0.35
                    self._ctrl_down_at = 0.0
                    if clean_tap:
                        if self.double_ctrl_enabled and now - self._last_tap < 0.45:
                            self._last_tap = 0.0
                            x, y = winutil.cursor_pos()
                            self._fire(self.on_double_ctrl, x, y)
                        else:
                            self._last_tap = now
                    else:
                        self._last_tap = 0.0
                elif down:
                    self._ctrl_dirty = True
                    self._last_tap = 0.0
                    if vk == VK_ESCAPE:
                        self._fire(self.on_escape)
                    elif vk not in MODIFIERS and not (winutil.key_down(VK_CONTROL) or winutil.key_down(winutil.VK_MENU)
                                                      or winutil.key_down(winutil.VK_LWIN)):
                        self._fire(self.on_word_typed if vk in BOUNDARY else self.on_key_typed)
        return user32.CallNextHookEx(None, n_code, w_param, l_param)

    @staticmethod
    def _fire(cb, *args):
        if cb:
            try:
                cb(*args)
            except Exception:
                pass

    # --------------------------------------------------------------- lifecycle
    def start(self):
        ready = threading.Event()

        def run():
            self._tid = winutil.kernel32.GetCurrentThreadId()
            mp, kp = HOOKPROC(self._mouse), HOOKPROC(self._keyboard)
            self._procs = [mp, kp]  # keep references alive
            hm = user32.SetWindowsHookExW(WH_MOUSE_LL, mp, None, 0)
            hk = user32.SetWindowsHookExW(WH_KEYBOARD_LL, kp, None, 0)
            ready.set()
            msg = wt.MSG()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
            user32.UnhookWindowsHookEx(hm)
            user32.UnhookWindowsHookEx(hk)

        self._thread = threading.Thread(target=run, name="synomeans-hooks", daemon=True)
        self._thread.start()
        ready.wait(3)

    def stop(self):
        if self._tid:
            user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)
