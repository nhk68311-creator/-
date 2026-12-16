@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo [1/3] Python
where py >nul 2>nul
if errorlevel 1 (
  winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements
  echo.
  echo  Python installed. CLOSE this window and run setup.bat ONE MORE TIME.
  pause
  exit /b 0
)
echo [2/3] FFmpeg
where ffmpeg >nul 2>nul
if errorlevel 1 winget install -e --id Gyan.FFmpeg --accept-source-agreements --accept-package-agreements
echo [3/3] Editor packages (private .venv folder - other programs are NOT changed)
if not exist ".venv\Scripts\python.exe" py -3 -m venv .venv
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install pillow numpy "opencv-python-headless<5" nara_wpe soundfile
echo.
echo Done. If FFmpeg was just installed, close this window before using make_video.bat.
pause
