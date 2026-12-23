@echo off
cd /d "%~dp0"
py -3.12 -m venv .venv-build || goto :fail
call .venv-build\Scripts\activate.bat || goto :fail
python -m pip install --upgrade pip || goto :fail
pip install -r requirements.txt pyinstaller || goto :fail
python -m pytest -q || goto :fail
pyinstaller --noconfirm --clean CueForge.spec || goto :fail
pip freeze > requirements.lock.txt
set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" (
  echo Built dist\CueForge. Inno Setup 6 not found, so no installer was made.
  goto :done
)
"%ISCC%" build_tools\installer.iss || goto :fail
echo Installer: dist\installer\CueForge-Setup.exe
:done
pause
exit /b 0
:fail
echo BUILD FAILED. Read the messages above.
pause
exit /b 1
