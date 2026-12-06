@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo.
echo   Taking showcase screenshots with sample data (your own clips are not used)...
".venv\Scripts\python.exe" ClipVault.pyw --screenshots
echo.
echo   Done: docs\screenshots
pause
