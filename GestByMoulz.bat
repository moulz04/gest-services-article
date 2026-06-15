@echo off
title Lancement GestByMoulz

echo =========================================
echo    Lancement de l'application GestByMoulz
echo =========================================
echo.

:: Se deplacer dans le repertoire du projet
cd /d "C:\Users\dell\OD\Bureau\gestiomBois"

:: Lancer le serveur Flask dans une nouvelle fenetre CMD reduite
start "Serveur Flask GestionBois" /min cmd /c "python run.py"

:: Attendre 3 secondes pour que le serveur ait le temps de demarrer
echo Demarrage du serveur, veuillez patienter...
timeout /t 3 /nobreak > NUL

:: Ouvrir Chrome en mode navigation privee a l'adresse de l'app
echo Ouverture du navigateur...
start chrome -incognito http://127.0.0.1:5000

:: NB: Si Chrome n'est pas installe, mettez la ligne du dessus en commentaire (en ajoutant :: devant)
:: et de-commentez celle du dessous pour utiliser Microsoft Edge :
:: start msedge -inprivate http://127.0.0.1:5000

echo.
echo Application lancee avec succes ! Vous pouvez fermer cette fenetre.
