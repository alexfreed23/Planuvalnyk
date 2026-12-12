# OHoLex – by Oleksii Horbachevskyi

A fully local, Notion-style task and note manager. All data stays on your computer.

## Install (Windows)

Run `installer_output\OHoLex_Setup_<version>.exe` (no admin rights needed).
OHoLex lives in the system tray; right-click the icon for: open, "Відкрити в браузері"
(open in your normal browser), "Відкривати окремим вікном" (app window vs browser tab), data folder,
"Запускати з Windows" (autostart), restart server, quit.

Your data (database, attachments, logs) is stored in `%APPDATA%\OHoLex`,
separately from the program, so reinstalling or updating never touches it.

Backups: once a day on start, the database and attachments are zipped into `%APPDATA%\OHoLex\backups`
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
oholex/
├── main.py              FastAPI backend
├── requirements.txt
├── start.bat / start.sh
├── data/
│   └── oholex.db        SQLite database (auto-created)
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
