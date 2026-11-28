@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion
title Mon IA — Lien de partage
cd /d "%~dp0"

set CODE=%RANDOM%%RANDOM%
set CODE=%CODE:~0,6%

echo.
echo ============================================================
echo    PARTAGER VOTRE IA SUR INTERNET
echo ============================================================
echo.
echo  1. Votre IA demarre sur http://localhost:8765
echo  2. Un tunnel Cloudflare s'ouvre : vous obtenez un lien
echo     https://....trycloudflare.com  utilisable partout
echo     (telephone, autre PC, autre ville)
echo.
echo  CODE D'ACCES de cette session :  %CODE%
echo  (il sera demande a la premiere ouverture du lien)
echo.
echo  Laissez cette fenetre OUVERTE : elle fait tourner le tunnel.
echo  Ctrl+C pour couper le partage.
echo.
pause

where python >nul 2>&1
if errorlevel 1 (
  echo [X] Python introuvable. Installez-le depuis python.org en cochant
  echo     "Add python.exe to PATH".
  pause
  exit /b 1
)

rem --- cloudflared : telechargement au premier lancement ---
set CF=cloudflared.exe
if not exist "%CF%" (
  echo Telechargement de cloudflared.exe (une seule fois, ~35 Mo)...
  powershell -NoProfile -Command "try { Invoke-WebRequest -Uri 'https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe' -OutFile 'cloudflared.exe' } catch { exit 1 }"
  if not exist "%CF%" (
    echo.
    echo [X] Telechargement impossible. Verifiez votre connexion Internet,
    echo     ou telechargez cloudflared manuellement :
    echo     https://github.com/cloudflare/cloudflared/releases/latest
    echo     puis placez cloudflared.exe dans ce dossier et relancez.
    pause
    exit /b 1
  )
)

rem --- 1) le serveur, protege par le code ---
echo.
echo Demarrage de l'IA...
set MON_IA_CODE=%CODE%
set MON_IA_NOBROWSER=1
start "Mon IA (serveur)" /min cmd /c "python server.py"
timeout /t 10 >nul

rem --- 2) le tunnel ---
echo Ouverture du tunnel public...
echo.
echo ============================================================
echo   Cherchez ci-dessous la ligne  https://xxxxx.trycloudflare.com
echo   Ajoutez  /?c=%CODE%  a la fin pour entrer directement.
echo ============================================================
echo.
"%CF%" tunnel --url http://localhost:8765

echo.
echo Tunnel ferme. L'IA locale continue sur http://localhost:8765
pause
