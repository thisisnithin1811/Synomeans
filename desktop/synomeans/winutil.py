"""Small Win32 helpers (ctypes only). All coordinates are physical screen pixels."""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import time

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

ULONG_PTR = ctypes.c_size_t

# ------------------------------------------------------------ SendInput

INPUT_MOUSE, INPUT_KEYBOARD = 0, 1
KEYEVENTF_KEYUP, KEYEVENTF_UNICODE = 0x2, 0x4
MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP = 0x2, 0x4
VK_CONTROL, VK_MENU, VK_SHIFT, VK_LWIN, VK_RWIN = 0x11, 0x12, 0x10, 0x5B, 0x5C
VK_RIGHT, VK_C = 0x27, 0x43
VK_MASK = 0xE8  # unassigned key: stops Alt from opening an app's menu bar after Alt+click


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD), ("time", wt.DWORD),
                ("dwExtraInfo", ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wt.DWORD), ("wParamL", wt.WORD), ("wParamH", wt.WORD)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wt.DWORD), ("u", _INPUTUNION)]


# Marks our own synthetic input so the hooks can ignore it.
OUR_TAG = 0x53594E4F  # "SYNO"


def _send(inputs):
    arr = (INPUT * len(inputs))(*inputs)
    user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))


def _key(vk=0, scan=0, flags=0):
    i = INPUT(type=INPUT_KEYBOARD)
    i.u.ki = KEYBDINPUT(vk, scan, flags, 0, OUR_TAG)
    return i


def tap_key(vk: int, times: int = 1):
    for _ in range(times):
        _send([_key(vk), _key(vk, flags=KEYEVENTF_KEYUP)])


def tap_mask_key():
    tap_key(VK_MASK)


def type_text(text: str):
    """Types any text into the focused app (works with every keyboard layout)."""
    seq = []
    for ch in text:
        b = ch.encode("utf-16-le")  # characters outside the BMP become two code units
        for cu in (int.from_bytes(b[i:i + 2], "little") for i in range(0, len(b), 2)):
            seq.append(_key(0, cu, KEYEVENTF_UNICODE))
            seq.append(_key(0, cu, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP))
    if seq:
        _send(seq)


def release_modifiers():
    """Lift Alt/Ctrl/Shift if the person is still holding them, so typed text isn't turned into shortcuts."""
    ups = []
    for vk in (VK_MENU, VK_CONTROL, VK_SHIFT):
        if user32.GetAsyncKeyState(vk) & 0x8000:
            ups.append(_key(vk, flags=KEYEVENTF_KEYUP))
    if ups:
        _send(ups)


def press_copy():
    _send([_key(VK_CONTROL), _key(VK_C), _key(VK_C, flags=KEYEVENTF_KEYUP), _key(VK_CONTROL, flags=KEYEVENTF_KEYUP)])


def double_click_at(x: int, y: int):
    old = wt.POINT()
    user32.GetCursorPos(ctypes.byref(old))
    user32.SetCursorPos(int(x), int(y))
    for _ in range(2):
        a = INPUT(type=INPUT_MOUSE); a.u.mi = MOUSEINPUT(0, 0, 0, MOUSEEVENTF_LEFTDOWN, 0, OUR_TAG)
        b = INPUT(type=INPUT_MOUSE); b.u.mi = MOUSEINPUT(0, 0, 0, MOUSEEVENTF_LEFTUP, 0, OUR_TAG)
        _send([a, b])
    time.sleep(0.05)
    user32.SetCursorPos(old.x, old.y)


def key_down(vk: int) -> bool:
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


# ------------------------------------------------------------ windows & monitors

user32.WindowFromPoint.restype = wt.HWND
user32.WindowFromPoint.argtypes = [wt.POINT]
user32.GetAncestor.restype = wt.HWND
user32.GetAncestor.argtypes = [wt.HWND, wt.UINT]
user32.MonitorFromPoint.restype = wt.HANDLE
user32.MonitorFromPoint.argtypes = [wt.POINT, wt.DWORD]
user32.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.UINT]
user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
user32.GetForegroundWindow.restype = wt.HWND
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]

HWND_TOPMOST = wt.HWND(-1)
SWP_NOSIZE, SWP_NOACTIVATE, SWP_SHOWWINDOW = 0x1, 0x10, 0x40


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT), ("rcWork", wt.RECT), ("dwFlags", wt.DWORD)]


def cursor_pos() -> tuple[int, int]:
    p = wt.POINT()
    user32.GetCursorPos(ctypes.byref(p))
    return p.x, p.y


def work_area(x: int, y: int) -> tuple[int, int, int, int]:
    mon = user32.MonitorFromPoint(wt.POINT(int(x), int(y)), 2)  # nearest monitor
    mi = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
    user32.GetMonitorInfoW(mon, ctypes.byref(mi))
    r = mi.rcWork
    return r.left, r.top, r.right, r.bottom


def window_rect(hwnd: int) -> tuple[int, int, int, int]:
    r = wt.RECT()
    user32.GetWindowRect(wt.HWND(hwnd), ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


def move_window(hwnd: int, x: int, y: int):
    user32.SetWindowPos(wt.HWND(hwnd), HWND_TOPMOST, int(x), int(y), 0, 0, SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW)


def place_near(hwnd: int, anchor: tuple[int, int, int, int], gap: int = 8, align_right: bool = False):
    """Put a popup just below the anchor rect (or above it if there is no room), kept on screen."""
    l, t, r, b = window_rect(hwnd)
    w, h = r - l, b - t
    al, at, ar, ab = anchor
    wl, wtp, wr, wb = work_area((al + ar) // 2, (at + ab) // 2)
    x = ar - w if align_right else al
    x = max(wl + 8, min(x, wr - w - 8))
    y = ab + gap
    if y + h > wb - 8:
        y = at - gap - h if at - gap - h >= wtp + 8 else max(wtp + 8, wb - h - 8)
    move_window(hwnd, x, y)


def point_in_window(hwnd: int, x: int, y: int) -> bool:
    l, t, r, b = window_rect(hwnd)
    return l <= x < r and t <= y < b


def process_id_of_window(hwnd) -> int:
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(wt.HWND(hwnd), ctypes.byref(pid))
    return pid.value


def foreground_window():
    return user32.GetForegroundWindow()


def apps_use_dark_theme() -> bool:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return winreg.QueryValueEx(k, "AppsUseLightTheme")[0] == 0
    except OSError:
        return False


# ------------------------------------------------------------ DPAPI (protects the API key at rest)

class DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wt.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _blob(data: bytes) -> DATA_BLOB:
    buf = ctypes.create_string_buffer(data, len(data))
    return DATA_BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))


def protect(text: str) -> bytes:
    crypt32 = ctypes.WinDLL("crypt32")
    out = DATA_BLOB()
    if not crypt32.CryptProtectData(ctypes.byref(_blob(text.encode("utf-8"))), None, None, None, None, 0, ctypes.byref(out)):
        raise OSError("CryptProtectData failed")
    data = ctypes.string_at(out.pbData, out.cbData)
    kernel32.LocalFree(out.pbData)
    return data


def unprotect(data: bytes) -> str:
    crypt32 = ctypes.WinDLL("crypt32")
    out = DATA_BLOB()
    if not crypt32.CryptUnprotectData(ctypes.byref(_blob(data)), None, None, None, None, 0, ctypes.byref(out)):
        raise OSError("CryptUnprotectData failed")
    text = ctypes.string_at(out.pbData, out.cbData).decode("utf-8")
    kernel32.LocalFree(out.pbData)
    return text


# ------------------------------------------------------------ single instance

def acquire_single_instance(name: str = "Local\\SynomeansSingleInstance") -> bool:
    kernel32.CreateMutexW.restype = wt.HANDLE
    handle = kernel32.CreateMutexW(None, False, name)
    acquire_single_instance._handle = handle  # keep alive
    return ctypes.get_last_error() != 183  # ERROR_ALREADY_EXISTS
