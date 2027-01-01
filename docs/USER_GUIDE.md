# 🧞 DeskGenie User Guide

**Ask in plain English, and DeskGenie does the work on your computer.**

| | Jump to |
| --- | --- |
| ⬇️ | [**Install on Windows**](#install) |
| 🚀 | [**Ways to run it**](#running-modes) |
| 💬 | [**What to ask**](#examples) |
| ✨ | [**Features**](#features) |
| 🧠 | [**Memory**](#memory) |
| 🪄 | [**Skills**](#skills) |
| 🔌 | [**Connect other apps (MCP)**](#mcp) |
| 🧩 | [**Optional extras**](#extras) |
| 🛠️ | [**Troubleshooting**](#troubleshooting) |
| ❓ | [**FAQ**](#faq) |

---

<a name="install"></a>

## ⬇️ Install on Windows

**No Python or Git needed.**

1. Open the [**Releases page**](https://github.com/hemantvirmani/DeskGenie/releases).
2. Download **`DeskGenie-vX.X.X-windows.zip`**. Ignore the "Source code" archives, which GitHub adds automatically.
3. **Extract** the zip anywhere.
4. Run **`DeskGenie.exe`**.
5. Click **Settings** at the bottom left, then **Models**. Paste your OpenRouter key and click **Save**.

### 🔑 Where to get a key

| Provider | Key |
| --- | --- |
| ☁️ **`openrouter`** (default) | [Get one from OpenRouter](https://openrouter.ai/keys). One key covers Gemini, Claude and others. |
| 💻 **`ollama`** | No key needed. Run [Ollama](https://ollama.com) on your computer. |

### ⚙️ Settings

Click **Settings** at the bottom left to change the appearance (light or dark), your key, the models, your Google sign-in, scheduled skills, folder names, where new files are saved, and memory. Changes are saved at once and apply to your next message.

> 💡 **Tip:** Your settings are saved in `%LOCALAPPDATA%\DeskGenie\config.json`. **Open config.json** in Settings opens it for everything else, which the [configuration guide](CONFIGURATION.md) explains. A `config.json` next to `DeskGenie.exe` is used only if that one does not exist.

---

<a name="running-modes"></a>

## 🚀 Ways to run it

| Mode | Start it with | Best for |
| --- | --- | --- |
| 🖥️ **Desktop app** (recommended) | `DeskGenie.exe` | Everyday use |
| ⌨️ **Command line** | `python deskgenie.py --query "Merge all PDFs in my Downloads folder"` | One-off requests |

**🖥️ About the desktop app:**

- Opens in its **own window**, with no browser tab or terminal.
- The close button **minimizes it to the system tray**.
- Right-click the tray icon to **Open** or **Quit**.
- Only **one copy** runs at a time. Opening it again brings up the existing window.

---

<a name="examples"></a>

## 💬 What to ask

A new chat shows a few examples. Click one to put it in the message box, then change it if you like and send it. The chat gets its name from your first message. To change the name, point at the chat in the list and click the pencil.

**While DeskGenie works:**

- One line shows what it is doing now. **Show the steps** lists everything it did, also after the answer has arrived.
- **⏹️ Stop** ends the work. What was already done, such as a moved file, stays done.
- You can already type your **next message**, also in another chat. It waits as "Next" until it is its turn, and until then you can remove it with the ✕.

Below an answer, **Open** buttons open the files and folders that it names. Programs have no button.

| | Try asking |
| --- | --- |
| 📄 **PDFs** | "Extract the last 3 pages from report.pdf and save as summary.pdf" |
| 🖼️ **Images** | "Combine all images in my Downloads folder into a single PDF" |
| 📱 **Photos** | "Convert all HEIC photos in iPhone_Backup to JPG" |
| 🗂️ **Tidying up** | "Organize my Desktop folder by file type" |
| 🔍 **Finding files** | "Find my electricity bill from March" |
| 🚀 **Opening** | "Open the newest PDF in Downloads", or "Open Excel" |
| 📋 **Clipboard** | "Summarize what I copied", or "Copy that to my clipboard" |
| ⏰ **Reminders** | "Remind me at 5 to call the bank" |
| 📝 **Documents** | "Make an Excel budget for a trip to Japan, with totals" |
| 🗑️ **Deleting** | "Delete the .tmp files in Downloads" |
| ✏️ **Renaming** | "Rename all files matching IMG_* to vacation_{n}.jpg" |
| 👯 **Duplicates** | "Find duplicate files in my Documents folder" |
| 🎬 **Video** | "Compress movie.mp4 to under 100MB" |
| 🎵 **Audio** | "Extract audio from interview.mp4 as MP3" |
| 🔎 **Research** | "What papers on arXiv are there about diffusion models this week?" |
| 📧 **Email and calendar** | "Check my Gmail for unread messages from John this week"<br>"Reply to John that Friday at 3pm works"<br>"What's on my calendar tomorrow?" (see [setup](#mcp)) |

---

<a name="features"></a>

## ✨ Features

| | What it can do |
| --- | --- |
| 📄 **PDFs** | **Extract, delete, merge or split** pages<br>Turn pages into **PNG or JPG** images<br>Extract **text** |
| 🖼️ **Images** | **Convert** between HEIC, PNG, JPG, WebP, BMP, GIF and TIFF, one at a time or a whole folder<br>**Resize** and **compress**<br>Combine images into a **PDF**<br>**Answer questions** about a photo or screenshot, including any text in it |
| 📁 **Files** | **Find** files by name, type, date or the text inside (PDF, Word, Excel and text files)<br>**Move, copy and rename** files and folders<br>**Delete** to the Recycle Bin, after you approve<br>**Rename in bulk** with patterns such as `{n}` and `{date}`<br>**Organize** a folder by type, extension or date<br>Find **duplicates**<br>**List** what is in a folder<br>**Read and write** text files (.txt, .md, .csv, .json) |
| 🚀 **Opening things** | **Open** files, folders, web links and installed apps<br>Asks first before running a program or script. Opening apps by name works on Windows only |
| 📋 **Clipboard** | **Read** the text, files or screenshot you copied, when you ask<br>**Copy** an answer, ready to paste<br>Won't read passwords that a password manager marks as private |
| 📊 **Data** | **Answer questions** about Excel and CSV files<br>Run **Python** for calculations and data tasks |
| 📝 **Documents** | **Create** Word documents with headings, lists and tables<br>**Create** Excel workbooks with several sheets and formulas<br>**Read** Word files (.docx)<br>Convert **Word** to PDF (needs [Microsoft Word](#extras))<br>Save the text of an image or scan to a file (OCR, needs [Tesseract](#extras)) |
| 🎬 **Audio and video** | **Extract audio** from a video<br>**Compress** a video to a target size<br>Show **details** such as duration, resolution and codec<br>**Transcribe** MP3 recordings, using Google's speech service |
| 🔎 **Web and research** | **Search** the web with DuckDuckGo<br>Look things up on **Wikipedia, arXiv and YouTube**<br>**Read** web pages and **download** files<br>Call web APIs (GET, POST and DELETE) |
| ⏰ **Reminders** | **Remind** you once, at a time or after some minutes, with a Windows notification<br>**List** and **cancel** them<br>DeskGenie must be running, in the tray is enough. A reminder missed while it was closed shows at the next start |
| 🪄 **Skills** | **Save** a set of steps under a name, such as "morning briefing", and run it by name. See [Skills](#skills). |
| 📅 **Scheduled tasks** | Run a [skill](#skills) at **set times**, such as every weekday at 8<br>Each result appears as a **new chat** marked "New" |
| 🧠 **Memory** | Remembers your chats and preferences. See [Memory](#memory). |
| 🔌 **Other apps** | Connects to Gmail, Google Calendar, Google Drive, Home Assistant and more. See [MCP](#mcp). |

> 🛡️ **Moving, copying, organizing, bulk renaming and converting a folder of images never replace an existing file.**
>
> ✏️ **Before any other tool replaces a file, DeskGenie asks you.** No answer within 5 minutes means no. Scheduled tasks can't replace files, so give their reports a new name each time, such as one with the date. A replaced file does not go to the Recycle Bin. Python code that DeskGenie writes also asks before it replaces files or starts another program, and it can't delete your files. The exceptions are files saved with the PyMuPDF or lxml libraries and changes to SQLite databases, which happen without asking.
>
> 🗑️ **Before deleting, DeskGenie shows you the list and waits for your yes.** No answer within 5 minutes means no. Scheduled tasks can't delete files, because nobody is there to approve. Drives without a Recycle Bin, such as network drives, are refused.

---

<a name="memory"></a>

## 🧠 Memory

DeskGenie remembers at **three levels**:

| Level | What it remembers | How it helps |
| --- | --- | --- |
| 💬 **Short-term** | The last few messages in this chat | You can say "sort them" or "do the same for the other folder" |
| 📚 **Episodic** | Past questions and answers from **any chat**, stored on your computer in ChromaDB | Related ones are found by meaning when you ask something new |
| 👤 **Semantic** | Lasting **facts about your preferences**, saved in `semantic_memory.md` | Included with every request. An AI model updates them after every few questions. |

### 🧹 Clear the memory

Type one of these in the chat:

| Command | Clears | Keeps |
| --- | --- | --- |
| **`/clear-episodic`** | Past questions and answers | Facts about you |
| **`/clear-semantic`** | Facts about you | Past questions and answers |
| **`/clear-memory`** | **Both** (full reset) | Nothing |

---

<a name="skills"></a>

## 🪄 Skills

A **skill** is a set of steps you save under a name, then run whenever you want.

| | Say |
| --- | --- |
| 💾 **Save** | "Create a skill called morning briefing: today's weather in Seattle, my calendar for today, then unread email from people I know"<br>"Save what we just did as a skill called weekly report" |
| ▶️ **Run** | "Morning briefing" or "Run my weekly report" |
| ✏️ **Change** | "Add one cricket headline to my morning briefing" |
| ⏰ **Schedule** | "Run my morning briefing every weekday at 8"<br>"What is scheduled?"<br>"Stop the morning briefing schedule" |
| 📋 **See or remove** | "What skills do I have?"<br>"Delete the weekly report skill" |

- Each skill is a plain text file in `%LOCALAPPDATA%\DeskGenie\skills`, so you can also edit it yourself.
- DeskGenie asks before it replaces or deletes a skill.
- Each **scheduled run** appears as a new chat marked "New", and a notification tells you when it is ready. The 10 newest unopened results of each skill are kept, and opened ones stay until you delete them.
- Click **Settings** > **Scheduled skills** to see them, switch them off for a while or delete them.
- DeskGenie must be running for that; in the tray is enough. If it was closed, the skill runs **once** when you start it.
- A scheduled run can read your email and calendar, but **cannot do anything that needs your yes**, such as sending an email.

---

<a name="mcp"></a>

## 🔌 Connect other apps (MCP)

**MCP** (Model Context Protocol) is a standard way for AI apps to use other apps and services.

- Works with **any MCP server**, including Home Assistant.
- **Gmail, Google Calendar and other Google services** work through Google's own servers. Click **Settings** > **Accounts** and follow the steps once, then click **Sign in**. The [configuration guide](CONFIGURATION.md#gmail-calendar-and-other-google-services) has more details. DeskGenie asks you before it sends an email or invites anyone.
- DeskGenie **asks before risky actions** in other apps, such as unlocking a door. You choose [what it may do without asking](CONFIGURATION.md#risky-actions).
- Uses the **same format as Claude Code**: paste an `mcpServers` block into `config.json`.

---

<a name="extras"></a>

## 🧩 Optional extras

Install these **only if you need the feature**:

| Extra | Needed for | 🪟 Windows | 🍎 macOS | 🐧 Linux |
| --- | --- | --- | --- | --- |
| [**FFmpeg**](https://ffmpeg.org/) | Audio and video | `choco install ffmpeg` | `brew install ffmpeg` | `apt install ffmpeg` |
| [**Tesseract**](https://github.com/tesseract-ocr/tesseract) | OCR to a file | [Installer](https://github.com/UB-Mannheim/tesseract/wiki) | `brew install tesseract` | `apt install tesseract-ocr` |
| **Microsoft Word** | Word to PDF | Install Word | Install Word | Not supported |

---

<a name="troubleshooting"></a>

## 🛠️ Troubleshooting

| Problem | Fix |
| --- | --- |
| 📱 **HEIC conversion fails** | Run `pip install pillow-heif` |
| 🎬 **Video processing fails** | Install [FFmpeg](#extras) and make sure it is in your system PATH |
| 🔤 **OCR isn't working** | Install [Tesseract](#extras) and make sure it is in your PATH. On Windows, also set `TESSDATA_PREFIX`. |
| 📝 **Word to PDF fails** | Make sure Microsoft Word is installed. This feature doesn't work on Linux. |
| 🤔 **DeskGenie says it can't do something** | Set `logging.level` to `"DEBUG"` in `config.json` and try again to see every tool it used |

---

<a name="faq"></a>

## ❓ FAQ

**Can I run DeskGenie without the desktop app?**

Yes. Use the **command line**: see [Ways to run it](#running-modes).

**How do I see frontend code changes as I make them?**

Run these in two terminals:

```powershell
# Terminal 1 — frontend
cd frontend
npm run dev

# Terminal 2 — the app. Quit DeskGenie in the tray first, because only one copy runs at a time.
$env:DESKGENIE_PAGE = "http://localhost:5173"     # Git Bash, Linux, macOS: export DESKGENIE_PAGE=http://localhost:5173
python deskgenie.py
```
