@echo off
chcp 65001 >nul
title Mon IA
cd /d "%~dp0"

echo ============================================
echo   MON IA - demarrage
echo ============================================
echo.

rem --- 1. Python present ? ---
where python >nul 2>&1
if errorlevel 1 (
    echo [X] Python n'est pas installe ou pas dans le PATH.
    echo     Installez-le ici : https://www.python.org/downloads/
    echo     Pendant l'installation, cochez "Add python.exe to PATH".
    echo.
    pause
    exit /b 1
)

rem --- 2. numpy present ? sinon on l'installe ---
python -c "import numpy" >nul 2>&1
if errorlevel 1 (
    echo [1/2] Installation de numpy (une seule fois, patientez)...
    python -m pip install --upgrade pip >nul 2>&1
    python -m pip install numpy
    if errorlevel 1 (
        echo.
        echo [X] L'installation de numpy a echoue.
        echo     Essayez : python -m pip install --upgrade pip
        echo     puis     : python -m pip install numpy
        echo.
        pause
        exit /b 1
    )
)

rem --- 3. ouverture du navigateur dans quelques secondes ---
start "" cmd /c "timeout /t 5 >nul & start "" http://localhost:8765"

echo [2/2] Demarrage du serveur...
echo.
echo   >>> Votre navigateur va s'ouvrir sur http://localhost:8765
echo   >>> Pour arreter : fermez cette fenetre ou appuyez sur Ctrl+C
echo.

python server.py

echo.
echo Le serveur s'est arrete.
pause
