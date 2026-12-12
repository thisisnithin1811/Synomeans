# Synomeans for Windows

Meanings and synonyms for **any word, in any app**: WhatsApp, Edge, Chrome, Word, Outlook, Teams, PDFs, and even text inside images and videos.

## How to use

| Do this | You get |
|---|---|
| **Hold Alt and click** any word | The meaning *as used in that sentence*, synonyms and other meanings. If the word is part of a phrase (clicking *up* in "I gave up smoking"), you get the phrase's meaning. |
| **Select a word or phrase, then tap Ctrl twice** | The meaning of what you selected, as one thing: *ice cream*, *give up*, *break the ice*. Select a longer passage to get every harder word in it explained. With nothing selected, it explains the word under the mouse. |
| **Just type** in any text box | A small hint for uncommon words you type. **Click a synonym to swap it in**, in the right form (stun → *stunned*). |

In a text box (a WhatsApp message, an email, a Word document), clicking a synonym **replaces the word**. In text you're only reading, clicking a synonym shows *its* meaning. Press **Esc** to close any popup.

Synomeans sits in the system tray (bottom-right of the taskbar). Click the tray icon to open the main window, where you can search for a word, see recent words, turn each feature on or off, or pause it.

### Why it beats a regular dictionary

- **Meaning in context**: "bank" next to "river" is a riverbank, not a money bank. A small AI model that runs on your PC (no internet, no account) reads the sentence to pick the right meaning.
- **Instant and offline**: the dictionary (WordNet, 117,000 meanings) is built in, so a look-up takes a few hundredths of a second, even without internet.
- **Works everywhere**: it reads text the way screen readers do, and falls back to Windows' built-in OCR for images, videos and scanned PDFs.
- **Swap words in place** in any app, without copy and paste.
- **Free**, with no account or API key. AI with your own key (Groq has a free plan) is optional (see below).
- **Private**: words are looked up on your PC. Only words the built-in dictionary doesn't have (slang, brand-new words) are sent, with their sentence, to free online dictionaries (and to the AI you chose, only if you added an API key). Nothing you type is recorded, and password boxes are always ignored.

## Optional: smarter meanings with AI (Groq, Claude or Grok)

Synomeans works fully without this. If you add your own API key, every Alt + click and every selected phrase is also checked by an AI that reads the whole sentence. That gets idioms, slang, brand-new words and the trickiest meanings right (the football *pitch*, *break the ice*). The built-in dictionary's meaning shows at once, and the AI's answer replaces it a moment later, marked **AI**. Typing hints stay free and offline.

| AI | Cost | Get a key |
|---|---|---|
| **Groq** (recommended to start) | **Free plan**, with daily limits. Answers in under a second. | [console.groq.com/keys](https://console.groq.com/keys): sign in, click **Create API Key**. Starts with `gsk_`. |
| **Claude** (Anthropic) | Paid, well under 1 cent per look-up. Add credit under Billing first. | [console.anthropic.com](https://console.anthropic.com/settings/keys): **API keys**, then **Create key**. Starts with `sk-ant-`. |
| **Grok** (xAI) | Paid, a fraction of a cent per look-up. xAI asks you to load credits first. | [console.x.ai](https://console.x.ai): **API Keys**, then create a key. Starts with `xai-`. |

**Groq** (with a Q) and **Grok** (with a K) are different companies. If you paste a key under the wrong one, Synomeans notices from how the key starts and saves it in the right place.

**To add a key:** open Synomeans (click its tray icon), scroll to **Optional: smarter meanings with AI**, choose the service, paste the key, pick a model and click **Save**. Synomeans checks the key straight away and tells you whether it works. The AI you saved last is the one in use. To turn AI off, click **Remove key**. When the free Groq limit runs out for the day, Synomeans simply shows the dictionary meaning.

Keys are encrypted with your Windows account and only sent to the company they belong to.

## Install

Most people should double-click **Install Synomeans (Windows).bat** in the main folder; see the [main README](../README.md). It sets everything up, including Python if needed.

## Run from source

Needs Python 3.11+.

```
python -m pip install -r requirements.txt
pythonw Synomeans.pyw
```

The first launch adds **Synomeans to the Start menu** and sets it to start with Windows (you can turn that off in the window).

## Build the installer for other people

```
powershell -ExecutionPolicy Bypass -File packaging\build.ps1 -CertThumbprint <your code-signing certificate>
```

This creates `Synomeans.exe` (no Python needed) and, if [Inno Setup 6](https://jrsoftware.org/isinfo.php) is installed, `SynomeansSetup.exe`. Both go to `%LOCALAPPDATA%\SynomeansBuild\dist`. The installer is per-user (no admin rights), adds Start-menu and desktop shortcuts and an optional start-with-Windows setting, and appears in **Settings → Apps** for uninstalling.

### Code signing is required to ship it

Windows 11's **Smart App Control** blocks unsigned programs outright, and SmartScreen warns about them ("Windows protected your PC"). Every professional app is signed, Grammarly included. To ship:

1. Get a code-signing certificate. Options: **Azure Artifact Signing** (formerly Trusted Signing; low monthly cost, check it's available in your country), or an OV certificate from a CA such as Sectigo, DigiCert or Certum.
2. Pass its thumbprint to `build.ps1` with `-CertThumbprint`. It signs both the app and the installer.

Until it's signed, run it from source as shown above.

## Where it works

| Works | Limits |
|---|---|
| Edge, Chrome, Firefox, WhatsApp, Word, Outlook, Teams, Notepad, most apps | **Google Docs** in a browser draws text on a canvas, so it's read with OCR (meanings work; replacing words doesn't). |
| Images, videos, games, scanned PDFs (via OCR) | Text recognition depends on the font size and contrast on screen. |
| Any text box, for synonym hints | Apps running **as administrator** can't be read by a normal app (a Windows security rule). |

## Files

- `synomeans/main.py`: app controller (triggers, popups, tray, typing assistant)
- `synomeans/screen_text.py`: reads words on screen (UI Automation + OCR) and swaps words in
- `synomeans/hooks.py`: system-wide Alt+click / Ctrl-Ctrl / typing detection (no keystrokes stored)
- `synomeans/offline.py`: offline look-up; picks the meaning that fits the sentence with WordNet, a part-of-speech tagger and a small on-device model
- `synomeans/dictionary.py`: look-up entry point; online fallback for words WordNet doesn't have
- `synomeans/ai.py`: optional AI look-ups (Groq, Claude or Grok) with the user's own API key
- `synomeans/data/`: the built-in dictionary, tagger and model (about 56 MB). Rebuild with `pip install nltk wordfreq` then `python tools/build_data.py`
- `synomeans/ui.py`: the card, panel, hint and main window
- `synomeans/ocr_helper.ps1`: talks to Windows' built-in OCR engine
- `packaging/`: build script and installer definition

## Credits

- [WordNet 3.0](https://wordnet.princeton.edu/) © Princeton University (WordNet licence).
- Word frequencies from [wordfreq](https://github.com/rspeer/wordfreq) by Robyn Speer (CC BY-SA 4.0).
- Part-of-speech tagger weights from [NLTK](https://www.nltk.org/) (Apache 2.0).
- Sentence model [all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) (Apache 2.0), run with [ONNX Runtime](https://onnxruntime.ai/).
