<div align="center">

<img src="docs/images/banner-en.png" alt="MiWen: local file search that can read" width="100%">

[简体中文](README.md) · **English**

[![Build](https://img.shields.io/github/actions/workflow/status/nibaba999/miwen/build.yml?branch=main&label=build&logo=githubactions&logoColor=white)](../../actions)
![Platforms](https://img.shields.io/badge/platforms-Windows%20%7C%20macOS-4d7cff)
![OCR](https://img.shields.io/badge/OCR-100%25%20offline-00a870)
![License](https://img.shields.io/badge/license-AGPL--3.0-f5a623)
![Python](https://img.shields.io/badge/Python-3.11-3776ab?logo=python&logoColor=white)
![Tests](https://img.shields.io/badge/tests-465%20passing-7b4dff)

<h3>Your files come when you call them.</h3>

Fast like Everything, except it can also **read**: text inside Word, Excel, PowerPoint and PDF,<br>
and even text in phone photos and scanned pages. Everything happens on your machine; not a single byte leaves it.<br>
<sub>(Formerly “文索 / WenSuo”. Renamed to “觅文 / MiWen” in v1.3.0. Just install the new version; your index and settings are kept.)</sub>

[⬇️ Download](#️-download) · [✨ Features](#-what-it-does) · [🔌 AI assistants](#-let-your-ai-assistant-use-it-too) · [🔒 Privacy](#-privacy-the-three-nevers) · [🙏 Everything](#-first-thank-you-everything) · [🤖 Vibe coding](#-a-vibe-coding-project) · [🤝 Contribute](#-build-it-with-me)

</div>

<br>

<img src="docs/images/search.png" alt="Searching for 'contract' finds a photographed contract, an Excel register, a Word lease and a scanned PDF" width="100%">

<p align="center"><sub>☝️ Searching “合同” (contract): a photo, a spreadsheet, a Word doc and a scanned PDF, all found in a blink.</sub></p>

> 🌏 Heads-up: the app's interface is in **Chinese** for now. Search works with any language, and English text is indexed and searchable.

---

## 🤔 Sound familiar?

- 📂 “I *know* I saved that file… what was it called again?”
- 📸 You snapped a contract, a receipt, a whiteboard. Two weeks later you're **scrolling your camera roll forever**.
- 🗂 Your files are named `IMG_2031.jpg`, `New Document (3).docx` and `FINAL_final_v2_really.pptx`.
- 🔍 Your OS search spins for a while, then proudly reports: **nothing found**.

**MiWen fixes exactly this.** Remember a few words that were *in* the file, and it does the rest.

## ✨ What it does

| | Feature | In one line |
|:-:|---|---|
| ⚡ | **Instant search** | Results as you type, around 0.1 s even across tens of thousands of files. Names and contents together |
| 🖼 | **Reads images** | Photos, screenshots, scans and scanned PDFs, all OCR'd on your own machine. Offline and free |
| ✨ | **Ask in plain words** | “That lease I signed last year”: AI brainstorms keywords, picks the best matches and says why |
| 📋 | **AI extraction** | Found a pile of contracts? Let AI read them and turn “party, amount, due date” into a table you can save to Excel |
| 🧺 | **Collection basket** | Gather files from all over, then copy them to one folder in a click, with an Excel list included |
| 🗂 | **AI tidy-up** | Turns `IMG_2031.jpg` into a human-readable title; spots document type, people and dates; fixes OCR typos |
| 🪶 | **Stays out of your way** | Indexing is hard-capped at about 20% CPU by default and drops to about 8% while you use the keyboard or mouse, or run on battery. OCR runs in "combined" mode: the system's own text recognition (Windows or Mac) reads first, and the built-in OCR re-reads only the lines it is unsure about, using about 1/5 of the CPU |
| 🔤 | **Pinyin search** | Type `htz` or `hetong` to find “合同章” |
| 🧠 | **Skips needless OCR** | Images whose file or folder name already says what they are (e.g. `2024 Sports Day/IMG_3307.jpg`) are found by name, not OCR'd |
| 📄 | **PDF page numbers** | Hits inside a PDF show which page they are on |
| 🧹 | **Duplicate finder** | Lists files with identical content and how much space they waste; never deletes anything |
| 👀 | **Live updates** | Create, rename or delete a file and the index catches up within seconds |
| 🔄 | **Self-update** | Get notified of new versions; one click in Settings downloads, verifies (SHA-256) and installs it, keeping your index and settings |
| 🪶 | **Tiny index** | Text is compressed and stored once: about 300 MB for 100k files, and you can move it to another disk in one click |
| 🔌 | **Works with AI assistants** | Claude Code, Codex, WorkBuddy, DeepSeek Harness and others can search it read-only over MCP or the command line. Off by default |
| 🔒 | **Read-only** | Never moves, renames, edits or deletes your files. “Export” always means copy |

**Formats it reads**: Word (docx / doc / wps / rtf) · Excel (xlsx / xls / et / csv) · PowerPoint · PDF (scanned too) · images (jpg / png / bmp / tif / webp) · OpenDocument · HTML · subtitles and lyrics · Markdown · JSON / XML / YAML · source code… Every other file is still findable by name.

> 💡 Wrong extension (an old .doc renamed to .docx)? Slightly broken file (a pptx saved by a quirky editor)? MiWen still does its best to get the words out.

### 👀 Click a result to see what it read

<img src="docs/images/detail.png" alt="Detail panel: a photographed expense form, its full text from local OCR, plus an AI title, person and date" width="100%">

<p align="center"><sub>A quick snap of an expense form: local OCR reads the whole thing (97% confidence), and AI gives it a proper title and spots the name and date.</sub></p>

### ✨ Forgot the name? Just describe it

<img src="docs/images/ai-find.png" alt="AI find: 'find the office lease I signed last year'. AI expands the keywords, then scores each result with a reason" width="100%">

<p align="center"><sub>AI turns your sentence into keywords (lease / rent / tenancy / contract…), searches locally, then scores each candidate and explains why.</sub></p>

AI is **optional**: every search feature works without it. If you do want it, bring your own:

> OpenAI · Claude · Gemini · DeepSeek · Qwen · Kimi · Zhipu GLM · Doubao · ERNIE · Hunyuan · SiliconFlow · local Ollama (fully offline) · any OpenAI-compatible API

Configure several and it falls back automatically when one fails. Set daily and monthly caps, so **your wallet never gets a surprise**.

## 🔌 Let your AI assistant use it too

Claude Code, Codex, WorkBuddy, DeepSeek Harness… today's AI assistants are smart, but they can't see what's on your computer. MiWen can be their eyes:

> **You**: Find the lease we signed with Yunfan Property. When does it end?<br>
> **Assistant**: (searches MiWen for “lease Yunfan”, reads the full contract) Found it: `我的文件/合同/2025 办公室租赁合同.docx`. The lease runs until February 2027…

| How | For | Setup |
|---|---|---|
| **MCP** | Claude Code, Codex, WorkBuddy, DeepSeek Harness and any MCP-capable assistant | Settings → AI assistants, copy the matching snippet |
| **Skill** | Assistants that support Skills (`SKILL.md`) | Settings → AI assistants → “Save to Desktop”, then import |
| **Command line** | Any program or script | `miwen-cli search contract --json` |

- 🔐 **Off by default**: turn on “Allow other programs to search” in Settings. Turning it off takes effect immediately.
- 👁 **Read-only**: assistants can only search and read the indexed text. They can't edit, move or delete anything.
- 🙈 **Masking**: ID numbers, phone numbers, bank cards and so on are hidden before results go out (optional).
- 📝 **Logged**: see which assistant searched what, and when, in Settings.
- ⚠️ Note: whatever the assistant reads is sent to the model it uses.

## 🏎 Benchmarks

Measured on an M2 laptop with 33,000 documents (130 MB of text):

| What | Result |
|---|---|
| Common-word search (with snippets) | **7–105 ms** |
| Index size | **163 MB** (the old version needed 868 MB: 81% smaller) |
| Name-only files (videos, archives…) | about **35 MB** per 100k files |
| Image OCR | about 1 s per image, several at once, with a time-remaining estimate |

## 🔒 Privacy: the three nevers

- **Never modifies**: read-only. Your original files are never moved, renamed, edited or deleted.
- **Never uploads**: indexing, OCR and search all run locally. Your files and images **never** leave your computer.
- **Never overshares**: file text is sent only when you use an AI feature, to the provider you chose, with ID numbers, phone numbers, bank cards and emails masked first. Apart from that, MiWen only asks GitHub and Gitee for the latest version at most once a day (no personal data; can be turned off in Settings).

Full details: **[Privacy policy](PRIVACY.md#english)**.

## ⬇️ Download

One click starts the download. All versions live under **[Releases](https://github.com/nibaba999/miwen/releases/latest)**. In mainland China, the **[Gitee mirror](https://gitee.com/general-he/miwen/releases)** is faster (same files, installers under 100 MB); in-app updates pick the faster side automatically.

| System | Installer | How to install |
|---|---|---|
| 🪟 Windows 10 / 11 (online, smaller) | **[MiWen-Windows-Online-Setup.exe](https://github.com/nibaba999/miwen/releases/latest/download/MiWen-Windows-Online-Setup.exe)** | Double-click and keep hitting “Next”. OCR components are downloaded during setup from the fastest mirror, and skipped if already present |
| 🪟 Windows 10 / 11 (full, works offline) | **[MiWen-Windows-Setup.exe](https://github.com/nibaba999/miwen/releases/latest/download/MiWen-Windows-Setup.exe)** | Double-click and keep hitting “Next”; MiWen lands in the Start menu and on the desktop |
| 🍎 Mac (Apple silicon: M1 / M2 / M3 / M4…) | **[MiWen-Mac-AppleSilicon.dmg](https://github.com/nibaba999/miwen/releases/latest/download/MiWen-Mac-AppleSilicon.dmg)** | Open it and drag MiWen into Applications |
| 🍏 Mac (Intel) | **[MiWen-Mac-Intel.dmg](https://github.com/nibaba999/miwen/releases/latest/download/MiWen-Mac-Intel.dmg)** | Same as above |

> 🤔 Not sure which Mac you have? Click  → “About This Mac”. If “Chip” starts with Apple M, pick Apple silicon; if it says Intel, pick Intel.

The app isn't code-signed (certificates are pricey 😅), so your OS may object the first time:

- **Windows**: if the installer shows “Windows protected your PC”, click “More info → Run anyway”.
- **Mac**: open “System Settings → Privacy & Security”, scroll down and click “Open Anyway”.

Then add the folders you want to search on the “索引” (Index) page, grab a coffee ☕, and you're set.

## 🙋 FAQ

<details>
<summary><b>How long does the first index take?</b></summary>

Documents are quick. What takes time is OCR on images and scans: about 1 second each. A progress bar shows the time remaining, and you can stop at any point and resume later. If a folder is all holiday photos, mark it “no OCR” and save yourself a lot of time.
</details>

<details>
<summary><b>Are my files uploaded anywhere?</b></summary>

No. OCR and search are fully local. Only when you choose to use an AI feature does any **text** (never files or images) go to the AI service *you* picked, and sensitive details are masked first.
</details>

<details>
<summary><b>Can it handle hundreds of thousands, or millions, of files?</b></summary>

Yes. The index is compressed: a million files, about a third of them with text, comes to roughly 3 GB, and you can move it to a bigger disk from Settings. Search speed mostly depends on how many results match; even common words come back in about 0.1 s.
</details>

<details>
<summary><b>Do I need AI?</b></summary>

Not at all. Search, OCR, the basket and live updates all work without it. AI is the cherry on top: plain-language search and batch titling.
</details>

## 🙏 First, thank you, Everything

**No [Everything](https://www.voidtools.com/), no MiWen.**

voidtools' Everything showed countless people that finding a file can be **instant, results before your finger leaves the key**. I modeled MiWen on it from day one. You could say MiWen grew up standing on Everything's shoulders:

- ⚡ **Search as you type**: no Enter key, no spinner. I learned that feel straight from Everything.
- 🔣 **Search syntax**: `ext:pdf`, `path:contracts`, `dm:thisweek`, `size:>10mb` follow the filter habits Everything users already know, which I kept on purpose, so there's nothing new to learn.
- 📋 **One box, one list**: a minimal interface where the results do the talking. My tip of the hat.

My goal with MiWen is to take Everything's speed half a step further: **search the words inside files, and inside photos, too**.

> Note: Everything is freeware by voidtools. MiWen uses none of its code and has no official connection with voidtools; this section is my thank-you as a long-time fan. On Windows I recommend using both: Everything for file names, MiWen for what's inside 😉

## 🤖 A vibe coding project

MiWen is my **vibe coding** experiment. I didn't write the code line by line. I described what I wanted in plain language to an AI coding assistant ([Claude Code](https://claude.com/claude-code)), then tried each build, pointed out problems and asked for more. Requirements, UI, code, tests, packaging and the GitHub build pipeline all came out of that conversation.

**What I learned:**

1. 🗣 **If you can describe the problem, you can build the tool.** I found the hard part is knowing what you want, not the syntax.
2. ✅ **Tests are the seatbelt.** AI writes fast and sometimes wrong. With 465 tests behind me, big changes stopped being scary.
3. 📂 **Try it on real files.** Green tests don't mean it works in practice. An old .doc that came out as garbage only turned up when I tried my own real files, and that's why MiWen now has its own Word 97 parser.
4. 📏 **Talk in numbers.** “Feels big” became “35 MB → 3.2 MB”; “feels slow” became “105 ms”. Numbers tell the AI where to optimize, and tell me whether it actually got better.
5. 🧑‍✈️ **I keep the steering wheel.** The AI writes the code; I decide whether it's what I actually wanted.

## 🤝 Build it with me

MiWen is young, and **I'd love other authors to join me**, whether you're a seasoned developer or want to try vibe coding yourself.

- 🐛 **Bugs and ideas**: open an [Issue](../../issues). Your OS and the file type help a lot.
- 🔧 **Code**: fork, change, get `python tests/run_tests.py` all green, then open a Pull Request. AI-written code is welcome too, as long as the tests pass ✅
  By contributing, you agree to license your contribution under AGPL-3.0 and allow me to include it in separate commercial licenses.
- 💡 **Want something to pick up?** Here's what I'd most like to build, free to claim:
  - 🌍 An English UI (i18n)
  - 🐧 Linux support
  - ⚡ Using the Everything SDK on Windows to speed up file-name indexing
  - 📑 More formats: email (.eml / .msg), e-books (.epub), files inside archives
  - 🔌 One-click plugin packages for Claude Code, Codex, DeepSeek Harness and others
  - 🔏 Code signing and a proper release process

### 🛠 Dev setup

```bash
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python app.py                  # desktop app
python devserver.py            # or open the UI in a browser: http://127.0.0.1:8765/
python tests/run_tests.py      # 465 end-to-end tests (uses a local fake AI server, never real services)
```

Every push to `main` makes GitHub Actions test and build on Windows, Apple-silicon macOS and Intel macOS. Pushing a `v*` tag publishes a Release.

## 💜 Thanks to these open-source projects

MiWen runs on the open-source projects and services below, and I'm genuinely grateful to every one of them. Each deserves a ⭐:

| Project | What it does in MiWen |
|---|---|
| [SQLite](https://sqlite.org/) · FTS5 | Index database and full-text search: the heart of MiWen |
| [RapidOCR](https://github.com/RapidAI/RapidOCR) | Local OCR for photos and scans (models from [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR)) |
| [pypinyin](https://github.com/mozillazg/python-pinyin) | Source data for the pinyin table used by pinyin search |
| [PyObjC](https://github.com/ronaldoussoren/pyobjc) | Calls macOS Vision text recognition |
| [PyWinRT](https://github.com/pywinrt/pywinrt) | Calls Windows text recognition (Windows.Media.Ocr) |
| [ONNX Runtime](https://github.com/microsoft/onnxruntime) | Runs the OCR models on your CPU |
| [PyMuPDF](https://github.com/pymupdf/PyMuPDF) ([MuPDF](https://mupdf.com/)) | Reads PDF text and renders scanned pages |
| [python-docx](https://github.com/python-openxml/python-docx) · [python-pptx](https://github.com/scanny/python-pptx) | Reads Word and PowerPoint |
| [openpyxl](https://foss.heptapod.net/openpyxl/openpyxl) · [xlrd](https://github.com/python-excel/xlrd) | Reads new and old Excel files, and writes the exported lists |
| [olefile](https://github.com/decalage2/olefile) | Opens the container of old .doc files for the Word 97 parser |
| [watchdog](https://github.com/gorakhargosh/watchdog) | Live file-change monitoring |
| [pywebview](https://github.com/r0x0r/pywebview) | Puts the web UI in a native desktop window |
| [pywin32](https://github.com/mhammond/pywin32) | Uses local Office on Windows for unusual files |
| [Anthropic Python SDK](https://github.com/anthropics/anthropic-sdk-python) | Talks to Claude models |
| [PyInstaller](https://github.com/pyinstaller/pyinstaller) | Packs it all into a double-clickable app |
| [Python](https://www.python.org/) | The foundation of it all |
| [GitHub Actions](https://github.com/features/actions) · [Shields.io](https://shields.io/) | GitHub Actions runs the tests and builds installers for all three platforms on every push; Shields.io makes the badges at the top |
| [Claude Code](https://claude.com/claude-code) | My AI pair programmer for the vibe coding |

I'm also grateful to DeepSeek, Qwen, Kimi, Zhipu, Ollama and the other model services that give plain-language search an optional brain.

## 📜 License

Copyright © 2026 nibaba999 and MiWen contributors. Released under the [GNU AGPL-3.0](LICENSE).

- ✅ Free to use, for individuals and companies, commercial use included.
- ✅ Free to study and modify.
- 📢 But if you **distribute** a modified version, or **offer it to others over a network**, you must publish **all of its source code** under the same AGPL-3.0 license.

In short: use it, change it, and please share your improvements back. No closed-source forks 🤝

Want to use MiWen in a closed-source commercial product? [Open an Issue](../../issues) and we can talk about a separate license.

> [PyMuPDF](https://github.com/pymupdf/PyMuPDF), which MiWen uses, is AGPL-3.0 too.

<div align="center"><sub>All files, names and companies in the screenshots are made-up demo data 🙈</sub><br><br>

**Like it? Drop a ⭐. Want to build it with me? [Open an Issue](../../issues) and say hi 👋**

</div>
