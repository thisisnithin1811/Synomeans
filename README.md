# Synomeans: instant word meanings and synonyms

Stop Googling words. Synomeans shows what a word means **in the sentence you're reading**, gives you synonyms, and helps you pick a better word while you write.

There are two parts. Use either, or both:

| | Works in | Best for |
|---|---|---|
| **Windows app** | Every app on your PC: WhatsApp, Word, Outlook, Teams, Edge, Chrome, PDFs, and even text in images and videos | Using it everywhere. Works offline, with an optional free AI. |
| **Browser extension** | Chrome, Edge and Brave | Reading and writing on websites |

Both are free, and you don't need an account.

---

## 1. Download

1. On this page, click the green **Code** button, then **Download ZIP**.
   (Direct link: [Synomeans-main.zip](https://github.com/thisisnithin1811/Synomeans/archive/refs/heads/main.zip))
2. **Before you open the ZIP**, right-click it, choose **Properties**, tick **Unblock** at the bottom, and click **OK**. Windows marks downloaded files as "from the internet"; unblocking lets the installer run.
3. Right-click the ZIP, choose **Extract All**, and extract it to a folder you'll keep, for example `Documents\Synomeans`. The browser extension runs from this folder, so don't delete it.

---

## 2. Windows app

### Install (about 5 minutes, one time)

1. In the extracted folder, double-click **`Install Synomeans (Windows).bat`**.
   - If a blue box says *"Windows protected your PC"*, click **More info**, then **Run anyway**.
   - If you don't have Python yet, the installer offers to install it for you (it's free). Type **Y** and press Enter.
2. Wait until it says **"Synomeans is installed."** The first time it downloads a few libraries, which takes a few minutes.
3. Synomeans starts and opens its window. From now on it's in the **system tray** (the **^** arrow at the bottom-right of the taskbar), in the Start menu, and on your desktop. It starts with Windows; you can turn that off in its window.

No admin rights are needed. Everything is installed for your Windows account only.

### How to use it

| Do this | You get |
|---|---|
| **Hold Alt and click** any word | Its meaning *as used in that sentence*, synonyms and other meanings. Clicking a word in a phrase (*up* in "I gave up smoking") explains the phrase. |
| **Select** a word or phrase, then **tap Ctrl twice** | The meaning of what you selected: *ice cream*, *give up*, *break the ice*. Select a longer passage to have every harder word in it explained. |
| **Just type** in any text box | A small hint with synonyms for less common words you type. **Click a synonym to swap it in**, in the right form (*stun* becomes *stunned*). |
| Click the **tray icon** | The main window: look up any word, see recent words, turn features on or off, pause, or add AI. |

In a text box (a message, an email, a document), clicking a synonym **replaces the word**. In text you're only reading, clicking a synonym shows *its* meaning. Press **Esc** to close any popup.

### Optional: smarter meanings with a free AI

Synomeans works fully without this. Its built-in dictionary (117,000 meanings) and a small on-device model pick the right meaning in about 4 out of 5 tricky sentences, instantly and offline. If you add an AI key, every Alt + click and selected phrase is also checked by an AI that reads the whole sentence. It gets idioms, slang, new words and the hardest cases right.

**Free option: Groq**

1. Go to [console.groq.com/keys](https://console.groq.com/keys) and sign in (Google sign-in works).
2. Click **Create API Key** and copy the key (it starts with `gsk_`).
3. Open Synomeans (tray icon), scroll to **Optional: smarter meanings with AI**, choose **Groq**, paste the key and click **Save**. It checks the key and says **"AI is on"**.

Groq's free plan has daily limits. When they run out, Synomeans just shows the dictionary meaning.

You can use **Claude** (Anthropic) or **Grok** (xAI) instead. Both are paid, a fraction of a cent per look-up, and the steps are shown in the app. (Groq, with a Q, and Grok, with a K, are different companies.) Your key is stored encrypted on your PC and only sent to the AI company you chose.

### Update or uninstall

- **Update:** download the new ZIP (steps 1 to 3 above) and run `Install Synomeans (Windows).bat` again. Your settings and word history are kept.
- **Uninstall:** double-click **`Uninstall Synomeans (Windows).bat`**. It asks whether to also delete your settings and history.

---

## 3. Browser extension (Chrome, Edge, Brave)

### Install (2 minutes)

1. Open `chrome://extensions` (in Edge: `edge://extensions`; in Brave: `brave://extensions`).
2. Turn on **Developer mode** (top-right in Chrome; left side in Edge).
3. Click **Load unpacked** and choose the **`extension`** folder inside the folder you extracted.
4. Pin it: click the puzzle-piece icon in the toolbar, then the pin next to **Synomeans**.
5. Refresh any tabs that were already open.

### How to use it

| You want to… | Do this |
|---|---|
| Know what a word means | **Double-click** it. A card shows the meaning *as used in that sentence*, plus synonyms. |
| Look up without clicking | **Point** at the word and **tap Ctrl**. |
| Understand a whole sentence | **Select** it, then click **Explain words**. You get the meaning of every harder word in it. |
| Find a better word while writing | Just type in any text box. A hint pops up for uncommon words; **click a synonym to swap it in**. |
| Look up a word yourself | Click the toolbar icon and type it. Your recent words are listed there too. |

Each feature can be switched off in the toolbar popup.

**Where the extension doesn't work:** Google Docs (use the popup search, or the Windows app, which reads it with OCR), Chrome's built-in PDF viewer, and browser pages like `chrome://` and the Web Store. For local files (`file://`), open `chrome://extensions`, then Synomeans, **Details**, and turn on **Allow access to file URLs**.

**Keep the folder:** Chrome loads the extension from the folder you chose. If you move or delete it, load it again.

---

## Privacy

- **Windows app:** words are looked up **on your PC**. Only a word the built-in dictionary doesn't have (slang, brand-new words) is sent, with its sentence, to the free dictionaries [dictionaryapi.dev](https://dictionaryapi.dev) and [Datamuse](https://www.datamuse.com/api/). If you add an AI key, the word and its sentence also go to that AI company.
- **Browser extension:** to look a word up, it sends the word and the words next to it to dictionaryapi.dev and Datamuse.
- Neither part records what you type, and password boxes are always ignored. There are no accounts, ads or tracking.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| The `.bat` file won't run, or nothing happens | Unblock the ZIP before extracting (Download, step 2), then extract it again. |
| *"An Application Control policy has blocked this file"* | Windows 11's **Smart App Control** blocks some files from the internet. Unblock the ZIP and extract again. If a library is still blocked, Smart App Control can be turned off under **Windows Security > App & browser control > Smart App Control** (note that it can't be turned back on without resetting Windows). |
| *"Synomeans needs Python 3.11 or newer"* and the automatic install didn't work | Install Python from [python.org/downloads](https://www.python.org/downloads/), tick **"Add python.exe to PATH"**, then run the installer again. |
| Alt + click does nothing in one app | Apps running **as administrator** can't be read by normal apps (a Windows security rule). Everywhere else, make sure Synomeans isn't paused (tray icon). |
| AI shows "key was rejected" | Check you chose the right service for your key: Groq keys start with `gsk_`, Claude keys with `sk-ant-`, Grok keys with `xai-`. |
| The first look-up after starting is slow | The dictionary and model load in the background for about a second after the app starts. Look-ups are instant after that. |

---

## For developers

```
extension/          Chrome / Edge extension (Manifest V3): load this folder unpacked
desktop/            Windows app (Python 3.11+, PySide6)
  Synomeans.pyw       entry point
  synomeans/          app code: offline.py (WordNet + on-device model), dictionary.py,
                      ai.py (optional Groq / Claude / Grok), ui.py, main.py, screen_text.py, hooks.py
  synomeans/data/     built-in dictionary, tagger and model (~56 MB)
  tools/build_data.py rebuilds synomeans/data (pip install nltk wordfreq)
  install.ps1         per-user installer used by "Install Synomeans (Windows).bat"
  packaging/          PyInstaller + Inno Setup build for a standalone .exe (needs code signing to ship)
```

Run from source: `cd desktop`, then `python -m pip install -r requirements.txt` and `python Synomeans.pyw`. More detail is in [desktop/README.md](desktop/README.md).

## Licence

Synomeans is released under the [MIT License](LICENSE). It includes WordNet 3.0, word frequencies from wordfreq, NLTK tagger weights and the all-MiniLM-L6-v2 model; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
