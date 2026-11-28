@echo off
chcp 65001 >nul
title Gardien MON IA - lien public
cd /d "%~dp0"
echo Le gardien surveille https://mon-ia.mon-ia-ai.workers.dev
echo S il tombe, il relance le tunnel et redeploie tout seul.
echo Laisse cette fenetre ouverte. Ctrl+C pour arreter.
echo.
python gardien.py
pause
