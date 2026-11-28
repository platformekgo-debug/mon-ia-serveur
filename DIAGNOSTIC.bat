@echo off
chcp 65001 >nul
title Mon IA — Diagnostic
cd /d "%~dp0"
echo.
echo ============================================================
echo   DIAGNOSTIC DE MON IA
echo ============================================================
echo.
where python >nul 2>&1
if errorlevel 1 (
  echo [X] Python n'est pas installe ou pas dans le PATH.
  echo     Reinstallez Python en cochant "Add python.exe to PATH".
  echo.
  pause
  exit /b 1
)
python diagnostic.py
echo.
echo Appuyez sur une touche pour fermer cette fenetre...
pause >nul
