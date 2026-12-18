@echo off
cd /d "%~dp0pprp" || exit /b 1
echo PPRP MRV Portal
echo Open http://127.0.0.1:5051 in your browser once the server starts.
echo Keep this window open. Press Ctrl+C to stop.
python app.py --open
if errorlevel 1 pause
