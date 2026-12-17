@echo off
title AutoCheck AI stoppen
cd /d "%~dp0"
echo  AutoCheck AI wordt gestopt...
docker compose stop
echo  Gestopt. Je gegevens blijven bewaard.
timeout /t 5 >nul
