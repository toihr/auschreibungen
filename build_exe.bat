@echo off
REM Baut Ausschreibungen.exe (einmalig auf einem Windows-PC mit Python ausfuehren)
cd /d "%~dp0"
py -3 -m venv .buildenv || python -m venv .buildenv
.buildenv\Scripts\python -m pip install -q -r requirements.txt pyinstaller
.buildenv\Scripts\pyinstaller --noconfirm --onefile --name Ausschreibungen --add-data "templates;templates" --add-data "static;static" app.py
echo.
echo Fertig: dist\Ausschreibungen.exe
pause
