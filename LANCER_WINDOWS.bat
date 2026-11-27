@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title Calculateur de moyenne LFBB (depuis les sources)
set "PY="
py -3 --version >nul 2>nul && set "PY=py -3"
if not defined PY (
  python --version >nul 2>nul && set "PY=python"
)
if not defined PY (
  echo Python 3.9 ou plus recent est necessaire : https://www.python.org/downloads/
  pause
  exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
  %PY% -m venv .venv || goto :erreur
)
if not exist ".venv\.installe" (
  ".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto :erreur
  ".venv\Scripts\python.exe" -m playwright install chromium || goto :erreur
  echo ok> ".venv\.installe"
)
".venv\Scripts\python.exe" server.py
pause
exit /b 0
:erreur
echo Erreur pendant l'installation. Supprimez le dossier .venv et recommencez.
pause
exit /b 1
