@echo off
chcp 65001 >nul
set PYTHONUTF8=1
if "%~1"=="" (
  echo.
  echo  Drag and drop an episode folder onto this file.
  echo.
  pause
  exit /b 1
)
if exist "%~dp0.venv\Scripts\python.exe" (
  "%~dp0.venv\Scripts\python.exe" "%~dp0make_video.py" "%~1"
) else (
  py -3 "%~dp0make_video.py" "%~1"
)
echo.
pause
