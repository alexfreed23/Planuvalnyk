# Planuvalnyk – by Oleksii Horbachevskyi

A fully local, Notion-style task and note manager. All data stays on your computer.

Formerly **OHoLex** (repository ToLeks). Version 2.2.5 renamed it: the installer updates the old app in place,
and on first start the data from `%APPDATA%\OHoLex` is copied to `%APPDATA%\Planuvalnyk` (the old folder is kept).

## Install (Windows)

Run `installer_output\Planuvalnyk_Setup_<version>.exe` (no admin rights needed).
Planuvalnyk lives in the system tray; right-click the icon for: open, "Відкрити в браузері"
(open in your normal browser), "Відкривати окремим вікном" (app window vs browser tab), data folder,
"Запускати з Windows" (autostart), restart server, quit.

Your data (database, attachments, logs) is stored in `%APPDATA%\Planuvalnyk`,
separately from the program, so reinstalling or updating never touches it.

Backups: once a day on start, the database and attachments are zipped into `%APPDATA%\Planuvalnyk\backups`
(the 14 newest are kept). Tray menu: "Зробити резервну копію" (now) and "Відновити з копії" (restore —
the current state is backed up first, then reload the page).

Build the installer yourself: double-click `build_installer.bat`
(runs the tests, then PyInstaller and Inno Setup). Tests only: `pytest tests`.

## Quick start (from source)

### Windows
Double-click `start.bat`

### macOS / Linux
```bash
chmod +x start.sh
./start.sh
```

Then open **http://localhost:8000** in your browser.

## Requirements

- Python 3.9+
- pip

## Features

- **Multiple collections** – tasks, notes, or mixed
- **Rich text styling** – font family, weight, size, italic, text color, background color, left-border tag
- **Light/dark theme** – toggle from the sidebar
- **Attachments** – images, PDFs, audio files, any file type
- **Audio recording** – built-in microphone capture
- **Subtasks** – any number under a task (any depth), counter 2/5, collapse; a task is completed only when all its subtasks are done (or together with them, after a prompt). Tab / Shift+Tab in a title nests / un-nests a task
- **Search & filters** (Ctrl+K) – one screen for all collections: words from titles and descriptions (any case, Cyrillic included), status filter All / Open / Today / Overdue / No date / Done, filter by tag; click a result to jump to the item
- **Tags** – on tasks and notes (`#tag` chips, suggestions from existing tags); click a tag to see everything with it
- **Ukrainian / English interface** – Ukrainian by default; the UA / EN button next to the theme switch (`static/js/i18n.js`)
- **Reminders from the tray** – a Windows notification about tasks due today and overdue (once a day per task); the tray menu shows how many are due today; can be turned off in the tray menu
- **Export / import** – a collection to Markdown (`.md`, Obsidian Tasks style: `- [ ] task 📅 2026-12-20 #tag`, subtasks indented, notes as `###`), to PDF via the print page («Save as PDF»); import a `.md` file as a new collection (button next to «+» in the sidebar; plain `- item` lists become tasks)
- **Drag & drop reordering**
- **Auto-save** – every change is persisted within 400ms
- **Optimistic UI** – never blocks waiting for the server

## Performance

- SQLite with WAL mode for concurrent reads
- Bulk attachment loading (one query for all items)
- Request deduplication on item save
- Stale-request cancellation when switching collections
- Listeners bound once at init – no accumulation

## Project structure

```
planuvalnyk/
├── main.py              FastAPI backend
├── mdio.py              Markdown export / import, print page (PDF)
├── reminders.py         tray reminders about tasks due today
├── requirements.txt
├── start.bat / start.sh
├── data/
│   └── planuvalnyk.db        SQLite database (auto-created)
├── logs/
│   └── server.log       Server logs
├── static/
│   ├── css/app.css
│   ├── js/app.js
│   ├── js/i18n.js       interface language (uk / en)
│   └── uploads/         User attachments
└── templates/
    └── index.html
```

## Logs

Server logs are written to `logs/server.log` – useful for debugging.

## License

Personal project. Free to use and modify.
