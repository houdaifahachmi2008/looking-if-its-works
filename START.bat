@echo off
title AutoCheck AI
cd /d "%~dp0"
echo.
echo  ==========================================
echo    AutoCheck AI wordt gestart...
echo  ==========================================
echo.

where docker >nul 2>nul
if errorlevel 1 (
  echo  Docker Desktop is nog niet geinstalleerd.
  echo  Installeer het eerst ^(gratis^), start de computer opnieuw op en dubbelklik dan opnieuw op START.bat.
  start "" "https://www.docker.com/products/docker-desktop/"
  pause
  exit /b 1
)

docker info >nul 2>nul
if not errorlevel 1 goto dockerok
echo  Docker Desktop wordt opgestart, even geduld...
if exist "%ProgramFiles%\Docker\Docker\Docker Desktop.exe" start "" "%ProgramFiles%\Docker\Docker\Docker Desktop.exe"
set /a tries=0
:waitdocker
timeout /t 5 /nobreak >nul
docker info >nul 2>nul
if not errorlevel 1 goto dockerok
set /a tries+=1
if %tries% lss 36 goto waitdocker
echo  Docker Desktop start niet. Open Docker Desktop zelf en probeer opnieuw.
pause
exit /b 1
:dockerok

echo  De eerste keer duurt dit 5 tot 15 minuten ^(alles wordt gedownload^). Daarna gaat het snel.
echo.
docker compose up -d --build
if errorlevel 1 (
  echo.
  echo  Er ging iets mis bij het starten. Zie de meldingen hierboven.
  pause
  exit /b 1
)

echo.
echo  Wachten tot de website klaar is...
set /a tries=0
:waitweb
timeout /t 3 /nobreak >nul
curl -s -o nul http://localhost:3000/ && goto webok
set /a tries+=1
if %tries% lss 100 goto waitweb
:webok

rem Snelkoppeling op het bureaublad (eenmalig)
if not exist "%USERPROFILE%\Desktop\AutoCheck AI.lnk" powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\AutoCheck AI.lnk');$s.TargetPath='%~dp0START.bat';$s.WorkingDirectory='%~dp0';$s.IconLocation='%SystemRoot%\System32\shell32.dll,13';$s.Save()" >nul 2>nul

start "" http://localhost:3000
echo.
echo  AutoCheck AI draait: http://localhost:3000
echo  Stoppen: dubbelklik op STOP.bat
echo.
timeout /t 8 >nul
