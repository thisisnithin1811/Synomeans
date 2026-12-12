"""Settings and word history, stored in %APPDATA%\\Synomeans."""
from __future__ import annotations

import base64
import json
import os
import sys
import time
import winreg
from pathlib import Path

from . import winutil

APP_NAME = "Synomeans"
DIR = Path(os.environ.get("APPDATA", str(Path.home()))) / APP_NAME
DIR.mkdir(parents=True, exist_ok=True)
SETTINGS_FILE = DIR / "settings.json"
HISTORY_FILE = DIR / "history.json"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"

DEFAULTS = {
    "alt_click": True,        # Alt + click a word
    "double_ctrl": True,      # tap Ctrl twice
    "typing": True,           # synonym hints while typing
    "ocr": True,              # read text in images / apps without accessibility
    "start_with_windows": True,
    "welcomed": False,
    # optional AI with the user's own key (Groq, Claude or Grok); off unless a key is added.
    # Keys are encrypted with the Windows account (DPAPI), base64.
    "ai_provider": "claude",
    "ai_model": "claude-opus-5-5",
    "api_key_protected": "",       # Claude
    "grok_model": "grok-4.20-0309-non-reasoning",
    "grok_key_protected": "",      # Grok (xAI)
    "groq_model": "openai/gpt-oss-120b",
    "groq_key_protected": "",      # Groq (free tier)
}
KEY_FIELD = {"claude": "api_key_protected", "grok": "grok_key_protected", "groq": "groq_key_protected"}
MODEL_FIELD = {"claude": "ai_model", "grok": "grok_model", "groq": "groq_model"}


class Settings:
    def __init__(self):
        self.data = dict(DEFAULTS)
        self.saved_keys = set()
        try:
            saved = json.loads(SETTINGS_FILE.read_text("utf-8"))
            self.data.update(saved)
            self.saved_keys = set(saved)
        except (OSError, ValueError):
            pass

    def __getitem__(self, k):
        return self.data.get(k, DEFAULTS.get(k))

    def __setitem__(self, k, v):
        self.data[k] = v
        self.save()

    def save(self):
        tmp = SETTINGS_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, indent=2), "utf-8")
        tmp.replace(SETTINGS_FILE)

    # ---- optional AI keys (Claude or Grok), encrypted with the Windows account (DPAPI) ----
    def get_key(self, provider: str) -> str:
        enc = self.data.get(KEY_FIELD.get(provider, ""))
        if not enc:
            return ""
        try:
            return winutil.unprotect(base64.b64decode(enc))
        except Exception:
            return ""

    def set_key(self, provider: str, value: str):
        value = (value or "").strip()
        self[KEY_FIELD[provider]] = base64.b64encode(winutil.protect(value)).decode() if value else ""

    def get_model(self, provider: str) -> str:
        return self[MODEL_FIELD.get(provider, "ai_model")]

    def set_model(self, provider: str, model: str):
        self[MODEL_FIELD[provider]] = model

    @property
    def ai(self) -> tuple[str, str, str]:
        """(provider, key, model) of the AI in use; key is "" when AI is off."""
        provider = self["ai_provider"] if self["ai_provider"] in KEY_FIELD else "claude"
        return provider, self.get_key(provider), self.get_model(provider)

    @property
    def api_key(self) -> str:
        """Key of the AI in use ("" = AI off)."""
        return self.ai[1]


# ---- start with Windows ----

def launch_command() -> str:
    if getattr(sys, "frozen", False):  # packaged Synomeans.exe
        return f'"{sys.executable}" --background'
    pyw = Path(sys.executable).with_name("pythonw.exe")
    main = Path(__file__).resolve().parent.parent / "Synomeans.pyw"
    return f'"{pyw}" "{main}" --background'


def is_start_with_windows() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, APP_NAME)
            return True
    except OSError:
        return False


def set_start_with_windows(on: bool):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, launch_command())
        else:
            try:
                winreg.DeleteValue(k, APP_NAME)
            except FileNotFoundError:
                pass


# ---- Start menu shortcut ----

def ensure_start_menu_shortcut():
    """Adds 'Synomeans' to the Start menu (the installer does this for packaged builds)."""
    if getattr(sys, "frozen", False):
        return
    programs = Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
    lnk = programs / "Synomeans.lnk"
    if lnk.exists() or not programs.exists():
        return
    import comtypes.client
    shell = comtypes.client.CreateObject("WScript.Shell", dynamic=True)
    sc = shell.CreateShortcut(str(lnk))
    root = Path(__file__).resolve().parent.parent
    sc.TargetPath = str(Path(sys.executable).with_name("pythonw.exe"))
    sc.Arguments = f'"{root / "Synomeans.pyw"}"'
    sc.WorkingDirectory = str(root)
    sc.IconLocation = str(Path(__file__).with_name("assets") / "icon.ico")
    sc.Description = "Meanings & synonyms for any word, in any app"
    sc.Save()


# ---- word history ----

def load_history() -> list:
    try:
        return json.loads(HISTORY_FILE.read_text("utf-8"))
    except (OSError, ValueError):
        return []


def add_history(word: str, definition: str):
    w = word.lower()
    hist = [h for h in load_history() if h.get("word") != w]
    hist.insert(0, {"word": w, "def": definition, "t": int(time.time())})
    try:
        HISTORY_FILE.write_text(json.dumps(hist[:200], indent=1), "utf-8")
    except OSError:
        pass
