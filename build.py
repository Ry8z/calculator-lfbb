#!/usr/bin/env python3
"""
build.py - Construit l'application autonome (aucune installation requise pour l'utilisateur final).

    pip install -r requirements-build.txt
    python build.py

Résultat : dist/Calculateur-LFBB-<système>-<architecture>.zip
(contient l'application et le navigateur Chromium). À exécuter sur chaque système cible
(Windows, macOS, Linux) : c'est ce que fait automatiquement le workflow GitHub fourni.

Windows / Linux : Chromium est embarqué dans l'application par PyInstaller.
macOS           : PyInstaller ne sait pas traiter les binaires de Chromium ; le navigateur est donc copié tel quel
                  dans le dossier « navigateur » à côté de l'application (server.py le détecte au lancement).
"""
import os, platform, shutil, subprocess, sys
from pathlib import Path

import stat, zipfile

NAME = "Calculateur-LFBB"
ROOT = Path(__file__).resolve().parent
SYSTEMES = {"win32": "windows", "darwin": "macos", "linux": "linux"}
systeme = SYSTEMES.get(sys.platform, sys.platform)
arch = platform.machine().lower().replace("amd64", "x64").replace("x86_64", "x64")
externe = sys.platform == "darwin"
navigateurs = ROOT / "navigateur-tmp"        # hors de « build/ », que PyInstaller --clean vide
env = {**os.environ, "PLAYWRIGHT_BROWSERS_PATH": str(navigateurs) if externe else "0"}

def zip_avec_liens(dossier, archive):
    """Archive ZIP qui conserve les liens symboliques et les droits d'exécution (indispensable sur macOS)."""
    base = dossier.parent
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
        for racine, dirs, fichiers in os.walk(dossier, followlinks=False):
            for nom in dirs + fichiers:
                chemin = Path(racine) / nom
                arc = chemin.relative_to(base).as_posix()
                if chemin.is_symlink():
                    zi = zipfile.ZipInfo(arc)
                    zi.create_system = 3
                    zi.external_attr = (stat.S_IFLNK | 0o777) << 16
                    z.writestr(zi, os.readlink(chemin))
                elif chemin.is_file():
                    z.write(chemin, arc)


print("1/3 Installation de Chromium…")
shutil.rmtree(navigateurs, ignore_errors=True)
subprocess.run([sys.executable, "-m", "playwright", "install", "chromium"], check=True, env=env)

# Icône de l'application (facultative) : icon.ico sous Windows, icon.icns sous macOS.
icone = None
if sys.platform == "win32" and (ROOT / "icon.ico").exists():
    icone = ROOT / "icon.ico"
elif sys.platform == "darwin" and (ROOT / "icon.icns").exists():
    icone = ROOT / "icon.icns"
option_icone = ["--icon", str(icone)] if icone else []

print("2/3 Construction de l'application (PyInstaller)…")
sep = os.pathsep
subprocess.run([
    sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onedir", "--name", NAME,
    *option_icone,
    "--add-data", f"calculateur_moyenne_lfbb_manuel.html{sep}.",
    "--collect-all", "playwright",
    "--exclude-module", "lxml", "--exclude-module", "tkinter",
    "server.py",
], check=True, env=env, cwd=ROOT)

print("3/3 Création de l'archive…")
dossier = ROOT / "dist" / NAME
if externe:
    shutil.copytree(navigateurs, dossier / "navigateur", symlinks=True)
shutil.copy(ROOT / "LISEZ-MOI.md", dossier / "LISEZ-MOI.md")
shutil.copy(ROOT / "LICENSE", dossier / "LICENSE")
archive = ROOT / "dist" / f"{NAME}-{systeme}-{arch}.zip"
archive.unlink(missing_ok=True)
if sys.platform == "win32":
    shutil.make_archive(str(archive.with_suffix("")), "zip", root_dir=ROOT / "dist", base_dir=NAME)
else:
    zip_avec_liens(ROOT / "dist" / NAME, archive)
print("OK :", archive)
