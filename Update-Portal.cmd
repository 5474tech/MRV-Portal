@echo off
cd /d "%~dp0"
if exist ".mrv-qt\Scripts\python.exe" (
 ".mrv-qt\Scripts\python.exe" portal_export.py
) else (
 python portal_export.py
)
pause
