#!/usr/bin/env bash
cd "$(dirname "$0")" || exit 1
PY=""
for c in python3 python; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' 2>/dev/null; then PY="$c"; break; fi
done
[ -z "$PY" ] && { echo "Python 3.9+ est nécessaire : https://www.python.org/downloads/"; read -r -p "Entrée pour fermer..." _; exit 1; }
[ -x ".venv/bin/python" ] || "$PY" -m venv .venv || exit 1
if [ ! -f ".venv/.installe" ]; then
  .venv/bin/python -m pip install --upgrade pip >/dev/null
  .venv/bin/python -m pip install -r requirements.txt && .venv/bin/python -m playwright install chromium && touch .venv/.installe || { echo "Erreur d'installation."; read -r -p "Entrée pour fermer..." _; exit 1; }
fi
.venv/bin/python server.py
read -r -p "Entrée pour fermer..." _
