@echo off
chcp 65001 >nul
title ClipVault build
cd /d "%~dp0"
echo.
echo   Building ClipVault.exe ...
if not exist ".venv\Scripts\python.exe" ( py -3 -m venv .venv || goto fail )
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements.txt pyinstaller || goto fail
".venv\Scripts\python.exe" ClipVault.pyw --write-icon build\ClipVault.ico || goto fail
".venv\Scripts\pyinstaller.exe" --noconfirm --clean --windowed --onedir --name ClipVault ^
  --icon build\ClipVault.ico ClipVault.pyw || goto fail
echo.
echo   Done: dist\ClipVault\ClipVault.exe
where iscc >nul 2>nul
if %errorlevel%==0 (
  iscc /Q installer\ClipVault.iss && echo   Installer: dist\ClipVault-Setup.exe
) else if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" (
  "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" /Q installer\ClipVault.iss && echo   Installer: dist\ClipVault-Setup.exe
) else (
  echo   For a one-click ClipVault-Setup.exe, install Inno Setup 6 ^(free, jrsoftware.org^) and run this again.
)
echo.
pause
exit /b 0
:fail
echo.
echo   Build failed. Take a screenshot of this window.
pause
exit /b 1
