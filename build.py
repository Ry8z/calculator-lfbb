#!/usr/bin/env python3
"""
build.py - Construit l'application autonome (aucune installation requise pour l'utilisateur final).

    pip install -r requirements-build.txt
    python build.py

Résultat : dist/Calculateur-LFBB-<système>-<architecture>.zip
(contient l'application et le navigateur Chromium embarqué). À exécuter sur chaque système cible
(Windows, macOS, Linux) : c'est ce que fait automatiquement le workflow GitHub fourni.
"""
import os, platform, shutil, subprocess, sys
from pathlib import Path

NAME = "Calculateur-LFBB"
ROOT = Path(__file__).resolve().parent
SYSTEMES = {"win32": "windows", "darwin": "macos", "linux": "linux"}
systeme = SYSTEMES.get(sys.platform, sys.platform)
arch = platform.machine().lower().replace("amd64", "x64").replace("x86_64", "x64")
env = {**os.environ, "PLAYWRIGHT_BROWSERS_PATH": "0"}      # Chromium installé DANS le paquet playwright

print("1/3 Installation de Chromium dans le paquet Playwright…")
subprocess.run([sys.executable, "-m", "playwright", "install", "chromium"], check=True, env=env)

print("2/3 Construction de l'application (PyInstaller)…")
sep = os.pathsep
subprocess.run([
    sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onedir", "--name", NAME,
    "--add-data", f"calculateur_moyenne_lfbb_manuel.html{sep}.",
    "--collect-all", "playwright",
    "--exclude-module", "lxml", "--exclude-module", "tkinter",
    "server.py",
], check=True, env=env, cwd=ROOT)

print("3/3 Création de l'archive…")
dossier = ROOT / "dist" / NAME
shutil.copy(ROOT / "LISEZ-MOI.md", dossier / "LISEZ-MOI.md")
shutil.copy(ROOT / "LICENSE", dossier / "LICENSE")
archive = shutil.make_archive(str(ROOT / "dist" / f"{NAME}-{systeme}-{arch}"), "zip", root_dir=ROOT / "dist", base_dir=NAME)
print("OK :", archive)
