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
├── requirements.txt
├── start.bat / start.sh
├── data/
│   └── planuvalnyk.db        SQLite database (auto-created)
├── logs/
│   └── server.log       Server logs
├── static/
│   ├── css/app.css
│   ├── js/app.js
│   └── uploads/         User attachments
└── templates/
    └── index.html
```

## Logs

Server logs are written to `logs/server.log` – useful for debugging.

## License

Personal project. Free to use and modify.
