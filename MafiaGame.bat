@echo off
rem Windows: kliknij dwukrotnie, aby otworzyc okienko gry.
rem Windows nie uruchomi gry z folderu sieciowego ani z WSL.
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
where pyw >nul 2>nul && (start "" pyw -3 gui.py & exit /b)
python --version >nul 2>nul && (start "" pythonw gui.py & exit /b)
echo Python not found. Install it from https://www.python.org/downloads/
echo and tick "Add python.exe to PATH".
echo.
echo Brak Pythona. Zainstaluj go z https://www.python.org/downloads/
echo i zaznacz "Add python.exe to PATH". Potem kliknij ten plik ponownie.
pause
