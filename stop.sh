#!/bin/bash
# Stops Planuvalnyk if the tray icon is not available (headless Linux, etc.)
cd "$(dirname "$0")"

if [ -f .planuvalnyk.pid ]; then
    PID=$(cat .planuvalnyk.pid)
    if kill -0 "$PID" 2>/dev/null; then
        echo "Stopping Planuvalnyk (PID $PID)..."
        kill "$PID"
        rm .planuvalnyk.pid
        echo "Stopped."
    else
        echo "Process $PID is not running."
        rm .planuvalnyk.pid
    fi
else
    # Fallback: kill any python running tray.py
    pkill -f "tray.py" && echo "Stopped." || echo "Planuvalnyk is not running."
fi
