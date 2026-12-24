@echo off
rem Windows. Example: start.bat --public --lang en
rem Windows cannot run the game from a network folder or from WSL.
set "HERE=%~dp0"
if "%HERE:~0,2%"=="\\" (
  echo This folder is on a network or in WSL, so the game cannot run from here.
  echo Copy the whole game folder to a Windows drive, e.g. the Desktop.
  echo.
  echo Ten folder jest w sieci albo w WSL i gra stad nie ruszy.
  echo Skopiuj caly folder gry na dysk Windows, np. na Pulpit,
  echo i uruchom ten plik z kopii.
  pause
  exit /b 1
)
cd /d "%~dp0"
set PY=py -3
%PY% --version >nul 2>nul || set PY=python
%PY% --version >nul 2>nul || goto nopython
%PY% start.py %*
if errorlevel 1 pause
exit /b

:nopython
echo Python not found. Install it from https://www.python.org/downloads/
echo and tick "Add python.exe to PATH".
echo.
echo Brak Pythona. Zainstaluj go z https://www.python.org/downloads/
echo i zaznacz "Add python.exe to PATH".
pause
exit /b 1
