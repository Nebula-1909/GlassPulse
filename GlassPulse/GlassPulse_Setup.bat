@echo off
title GlassPulse Setup & Builder
cd /d "%~dp0"

echo ============================================
echo   GlassPulse - Setup & EXE Builder
echo ============================================
echo.

echo [*] Closing running GlassPulse.exe if any...
taskkill /F /IM GlassPulse.exe >nul 2>&1
timeout /t 1 /nobreak >nul

python --version >nul 2>&1
if errorlevel 1 (
    echo [!] Python not found. Installing Python 3.12 via winget...
    winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
    if errorlevel 1 (
        echo [!] Failed to install Python. Please install Python 3.12 from https://www.python.org/downloads/
        pause
        exit /b 1
    )
    echo [+] Python installed! Please close this window and run GlassPulse_Setup.bat again.
    pause
    exit /b 0
)

if not exist ".venv\Scripts\python.exe" (
    echo [*] Creating virtual environment...
    python -m venv .venv
    if errorlevel 1 (
        echo [!] Failed to create .venv.
        pause
        exit /b 1
    )
)

".venv\Scripts\python.exe" -c "import PySide6, PIL, PyInstaller, winrt.windows.media.control" >nul 2>&1
if errorlevel 1 (
    echo [*] Installing dependencies...
    ".venv\Scripts\python.exe" -m pip install --upgrade pip -q
    ".venv\Scripts\python.exe" -m pip install PySide6 Pillow pyinstaller winrt-runtime winrt-Windows.Media.Control winrt-Windows.Storage.Streams winrt-Windows.Foundation
    if errorlevel 1 (
        echo [!] Failed to install dependencies.
        pause
        exit /b 1
    )
)

echo [*] Building standalone GlassPulse.exe...
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --onefile --windowed --name "GlassPulse" --icon="assets\icon.ico" --collect-all winrt --add-data "assets;assets" main.py
if errorlevel 1 (
    echo [!] Build failed.
    pause
    exit /b 1
)

echo [*] Creating Desktop and Start Menu shortcuts...
powershell -NoProfile -Command "$ws = New-Object -ComObject WScript.Shell; foreach ($dir in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))) { $s = $ws.CreateShortcut($dir + '\GlassPulse.lnk'); $s.TargetPath = '%~dp0dist\GlassPulse.exe'; $s.WorkingDirectory = '%~dp0dist'; $s.IconLocation = '%~dp0assets\icon.ico'; $s.Save() }"

echo.
echo [+] Installation complete! Executable: dist\GlassPulse.exe
echo [*] Launching GlassPulse...
start "" "%~dp0dist\GlassPulse.exe"
exit /b 0
