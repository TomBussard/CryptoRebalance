@echo off
setlocal
cd /d "%~dp0"
set "PY=.venv\Scripts\python.exe"
if exist "%PY%" goto dependances
echo Creation de l'environnement Python 3.12...
py -3.12 -m venv .venv 2>nul
if errorlevel 1 python -m venv .venv
if not exist "%PY%" goto erreur

:dependances
"%PY%" -c "from importlib.util import find_spec; import sys; sys.exit(not all(find_spec(m) for m in ['flask','numpy','pandas','pycoingecko','binance','websockets','requests','pytest']))"
if not errorlevel 1 goto demarrage
echo Installation des bibliotheques. Une connexion Internet est necessaire la premiere fois.
"%PY%" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto erreur

:demarrage
if /I "%~1"=="--test" (
    echo Tests hors ligne du projet Python POO
    "%PY%" -m pytest -q
    exit /b
)
echo Demarrage du projet Python POO depuis le dossier suivant :
cd
"%PY%" app.py --ouvrir
if not errorlevel 1 exit /b

:erreur
echo Echec du lancement. Verifiez Python 3.12 et consultez le README.md.
pause
exit /b 1
