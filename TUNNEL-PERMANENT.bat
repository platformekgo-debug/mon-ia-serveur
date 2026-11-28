@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion
title Mon IA — Tunnel permanent (compte Cloudflare)
cd /d "%~dp0"

echo.
echo ============================================================
echo    LIEN PERMANENT AVEC VOTRE COMPTE CLOUDFLARE
echo ============================================================
echo.
echo  Avant de commencer, vous avez besoin de DEUX choses
echo  depuis votre tableau de bord Cloudflare :
echo.
echo    1. Un tunnel cree        (Networking ^> Tunnels ^> Create a tunnel)
echo    2. Une route publiee     (onglet Routes ^> Add route ^> Published application)
echo       sous-domaine : mon-ia   domaine : votre-domaine.com
echo       Service URL  : http://localhost:8765
echo.
echo  Puis, sur la page du tunnel, cliquez sur "Install connector"
echo  et copiez le JETON (la longue chaine apres --token).
echo.
set /p TOKEN=Collez le JETON du tunnel puis Entree : 
if "%TOKEN%"=="" (
  echo Aucun jeton fourni. Arret.
  pause
  exit /b 1
)

where python >nul 2>&1
if errorlevel 1 (
  echo [X] Python introuvable. Installez-le depuis python.org
  echo     en cochant "Add python.exe to PATH".
  pause
  exit /b 1
)

if not exist cloudflared.exe (
  echo Telechargement de cloudflared.exe ^(une seule fois^)...
  powershell -NoProfile -Command "try { Invoke-WebRequest -Uri 'https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe' -OutFile 'cloudflared.exe' } catch { exit 1 }"
  if not exist cloudflared.exe (
    echo [X] Telechargement impossible. Verifiez votre connexion.
    pause
    exit /b 1
  )
)

echo.
echo Demarrage de l'IA sur le port 8765...
set MON_IA_NOBROWSER=1
start "Mon IA (serveur)" /min cmd /c "python server.py"
timeout /t 8 >nul

echo Ouverture du tunnel permanent...
echo.
echo ============================================================
echo   Votre IA sera accessible a l'adresse que vous avez
echo   configuree dans Cloudflare (ex: https://mon-ia.votredomaine.com)
echo   Laissez cette fenetre OUVERTE. Ctrl+C pour arreter.
echo ============================================================
echo.
cloudflared.exe tunnel run --token "%TOKEN%"

echo.
echo Tunnel arrete. L'IA locale reste sur http://localhost:8765
pause
