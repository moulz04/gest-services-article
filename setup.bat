@echo off
echo ===================================================
echo   Installation de Python et des dependances
echo ===================================================

:: Vérifier si Python est installé
python --version >nul 2>&1
IF %ERRORLEVEL% NEQ 0 (
    echo Python n'est pas installe. Telechargement de Python...
    curl -o python-installer.exe https://www.python.org/ftp/python/3.11.6/python-3.11.6-amd64.exe
    
    echo Installation de Python en cours (cela peut prendre quelques minutes)...
    :: Installation silencieuse de Python avec ajout au PATH
    start /wait python-installer.exe /quiet InstallAllUsers=1 PrependPath=1 Include_test=0
    
    echo Suppression de l'installateur...
    del python-installer.exe
    
    echo Rafraichissement des variables d'environnement...
    call refreshenv >nul 2>&1
) ELSE (
    echo Python est deja installe !
)

echo.
echo Installation des dependances du projet (requirements.txt)...
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

echo.
echo Termine ! Le projet est pret a etre utilise.
pause
