@echo off
setlocal
cd /d "%~dp0"

python -m pip install -r requirements.txt pyinstaller || goto :fail

python -m PyInstaller --noconsole --onefile --clean --name QuickTranslate ^
  --hidden-import pystray._win32 ^
  --hidden-import pynput.keyboard._win32 ^
  --hidden-import pynput.mouse._win32 ^
  main.py || goto :fail

if not exist "dist\config.json" copy /y config.json "dist\config.json" >nul

echo.
echo [OK] dist\QuickTranslate.exe  (config.json nam canh file exe)
goto :eof

:fail
echo.
echo [LOI] Build that bai.
exit /b 1
