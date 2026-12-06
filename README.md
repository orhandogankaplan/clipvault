# ClipVault

[Türkçe](README.tr.md)

A clipboard history for Windows that remembers everything you copy and finds it again in a keystroke. Press **Ctrl+Shift+V** anywhere.

Windows' own Win+V keeps 25 items, forgets them on restart and can't search. ClipVault keeps thousands, survives restarts, finds anything as you type, **even the words inside screenshots you copied**, and does a lot more with what you copy.

<p align="center">
  <img src="docs/screenshots/02-search-inside-screenshots.png" width="860" alt="Searching for 'access denied' finds a screenshot of an error dialog">
</p>

| | |
| --- | --- |
| ![Clip list with code preview](docs/screenshots/01-vault-dark.png) | ![Image gallery](docs/screenshots/03-image-gallery.png) |
| ![Snippets](docs/screenshots/04-snippets.png) | ![Light theme with a colour clip](docs/screenshots/08-light-theme.png) |
| ![Passwords are hidden](docs/screenshots/06-private-clips-hidden.png) | ![Keyboard shortcuts](docs/screenshots/07-keyboard-shortcuts.png) |
| ![Riso theme](docs/screenshots/09-riso-theme.png) | ![Turkish interface](docs/screenshots/10-turkish.png) |

**[Download for Windows](https://github.com/orhandogankaplan/clipvault/releases/latest)** (no Python needed)

## Features

**Find anything**
- Instant search across text, links, code and file paths. Accents and case don't matter: `sifre` finds `Şifre`.
- **Search inside screenshots.** Copied images are read with the OCR engine built into Windows 10 and 11, offline.
- Filters for links, code, images, colours, emails and paths, plus your own **collections** (Work, Recipes, …). Tab cycles through them.
- The list is grouped into Today, Yesterday, This week and so on. Matches are highlighted.

**Paste smarter**
- **Snippets:** save text you type often under a shortcut such as `;mail`, then type the shortcut in any app and it expands. Placeholders: `{date}`, `{time}`, `{weekday}`, `{clipboard}`, `{cursor}`.
- **Paste together:** mark several clips with Ctrl+Space, then Ctrl+Enter pastes them as one.
- **Paste one by one:** mark clips in order, press Ctrl+Q, then each Ctrl+V in any app pastes the next one. Ideal for filling in forms.
- **Paste as** UPPERCASE, lowercase, Title Case, one line, slug, formatted JSON, URL or Base64 encoded/decoded, Markdown link.
- **Ask Claude:** translate, fix spelling, shorten, make formal, summarise, explain or turn into a list (needs your own API key).
- **Edit** a clip before pasting it (Ctrl+E).

**Looks good**
- Looks native on Windows 11 by default (Fluent design, your Windows accent colour, light or dark to match Windows), with other themes to pick from: Riso, Riso Night, Glacier, Synthwave, Forest, Amber, Graphite.
- Frosted-glass background option, compact mode, and smooth animations throughout (all optional).
- Previews: full text, coloured code, images with their recognised text, colour values in HEX/RGB/HSL, and page titles with icons for links.

**Beyond the PC**
- **Phone link:** scan a QR code and your phone can copy your latest clips or send text to your PC over Wi-Fi. No account, no cloud, a new secret address every time.
- Show any clip as a QR code.
- **Statistics:** what you copy, from which apps, and how much.
- **Back up and restore** your whole history and snippets as one file.

**Grab text from anywhere on screen.** Press Ctrl+Alt+Shift+T, drag over text in a video, a picture, a PDF or an error box, and the text is on your clipboard.

**Sticky notes.** Pin any clip to the screen (Ctrl+N). Notes stay on top and come back after a restart.

**Files too.** Files you copy in Explorer are remembered and can be pasted again, and any clip can be dragged straight into another app. Images open in a gallery.

**Phone photos, plain-text paste, clean links**
- Send a photo or screenshot from your phone straight to your PC's clipboard.
- **Ctrl+Alt+Shift+V** pastes whatever is on the clipboard as plain text, without fonts or colours.
- Tracking junk (`utm_`, `fbclid`, `si`, `igsh` …) is removed from links as you copy them.

**English and Turkish.** Switch any time with the TR | EN button at the top. A short tour welcomes you on first start, and F1 shows every shortcut.

**Native look.** Windows 11 icons, Mica or frosted-glass background, and it opens right below your text cursor.

**Private by design**
- Everything stays in one SQLite file on your PC.
- Passwords, card numbers, IBANs and API keys you copy are recognised, hidden in the list (Ctrl+R shows them) and deleted after 10 minutes. Both are adjustable.
- Anything a password manager marks as private (Bitwarden, 1Password, KeePassXC and others) is never recorded, the same rule Win+V follows. You can also list apps to ignore.
- Nothing leaves your PC unless you use Ask Claude, link titles or the phone link, and each can be turned off.

## Keys

| Key | Action |
| --- | --- |
| Ctrl+Shift+V | Open or close ClipVault (changeable) |
| Up / Down, Page Up / Down | Move through the list |
| Enter | Paste into the previous window |
| Shift+Enter | Copy only |
| Ctrl+1 … Ctrl+9 | Paste that row |
| Ctrl+Space or Ctrl+click | Mark a clip |
| Ctrl+Enter | Paste marked clips together |
| Ctrl+Q | Paste marked clips one by one |
| Ctrl+K | All actions for the clip |
| Ctrl+J | Ask Claude |
| Ctrl+E | Edit (Ctrl+S saves) |
| Ctrl+P | Pin or unpin. Pinned clips are never deleted |
| Ctrl+T | Keep the window open when you click elsewhere |
| Ctrl+M | Compact view |
| Tab | Next filter |
| Shift+Delete | Delete the clip |
| Ctrl+R | Show or hide a private-looking clip |
| Ctrl+Alt+Shift+V | Paste as plain text, from any app (changeable) |
| Ctrl+N | Pin the clip to the screen as a sticky note |
| Ctrl+G or Ctrl+Alt+Shift+T | Grab text from the screen |
| F1 or ? | All shortcuts |
| Ctrl+, | Settings |
| Esc | Clear the search, then the marks, then close |

Start a search with `;` to find snippets.

## Install

You need [Python 3.10 or newer](https://www.python.org/downloads/). Tick "Add python.exe to PATH" during setup.

1. Download this repository and unzip it.
2. Double-click **`install.bat`** once. It installs what ClipVault needs into a local `.venv` folder, adds ClipVault to the Start menu and desktop, and starts it with Windows.
3. Press Ctrl+Shift+V anywhere.

If something goes wrong, ClipVault shows a dialog and writes details to `%APPDATA%\ClipVault\error.log`.

### Build ClipVault-Setup.exe

Double-click **`build.bat`**. It creates `dist\ClipVault\ClipVault.exe`, which runs without Python. If [Inno Setup 6](https://jrsoftware.org/isinfo.php) is installed, it also makes a one-click `dist\ClipVault-Setup.exe` installer that needs no admin rights.

## Where your data lives

`%APPDATA%\ClipVault\` holds `clipvault.db` (your history and snippets) and `settings.json`. Unused clips are removed after 30 days and the history is capped at 2,000 items; both are adjustable, and pinned clips are kept forever.

## Development

```
pip install PySide6 segno pytest
python -m pytest
python -m clipvault
```

| File | Role |
| --- | --- |
| `clipvault/showcase.py` | Sample vault and the README screenshots (`screenshots.bat`) |
| `clipvault/app.py` | Tray app, the vault window, recording, paste queue, snippets expansion |
| `clipvault/dialogs.py` | Settings, snippets, statistics, phone link and QR windows |
| `clipvault/widgets.py` | Animated empty state, code colouring, statistics charts |
| `clipvault/ui.py` | Palette, fonts, icons and styles shared by every window |
| `clipvault/store.py` | SQLite storage, FTS5 search, collections, snippets, stats, backup |
| `clipvault/classify.py` | Detects links, emails, code, paths and colours |
| `clipvault/ocr.py` | Windows OCR through PowerShell, on a background thread |
| `clipvault/snippets.py` | Placeholders and trigger detection |
| `clipvault/phone.py` | Token-protected local web page for the phone link |
| `clipvault/ai.py` | Claude API actions |
| `clipvault/linkmeta.py` | Page titles and icons for links |
| `clipvault/codehl.py` | Small tokenizer for code colouring |
| `clipvault/transforms.py` | Paste-as transforms |
| `clipvault/themes.py` | Themes, contrast-checked in the tests |
| `clipvault/privacy.py` | "Don't record this" clipboard flags, relative times, day groups |
| `clipvault/winapi.py` | Hotkey, keyboard hook, paste, glass, autostart (ctypes, no pywin32) |

## License

MIT
