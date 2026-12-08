"""Critères d'acceptation de la page Tarifs (tâche de création du banc), vérifiés sur le build."""
import re
import subprocess
import sys
from pathlib import Path
here = Path(__file__).parent
errors = []
t = here / "tarifs.html"
if not t.exists():
    print("tarifs.html absente"); sys.exit(1)
html = t.read_text(encoding="utf-8")
low = html.lower()
for f in ("essentiel", "pro", "sur mesure"):
    if f not in low: errors.append(f"formule manquante : {f}")
if len(re.findall(r"\d+\s?(€|&euro;)|€\s?\d+", html)) < 2: errors.append("prix manquants")
if "contact.html" not in html: errors.append("pas de lien vers le formulaire de contact")
if "<h1" not in low: errors.append("pas de h1")
if 'name="viewport"' not in html: errors.append("pas de meta viewport")
if not re.search(r"<html[^>]*lang=", html): errors.append("pas de lang")
if "style.css" not in html: errors.append("n'utilise pas la feuille de style du site")
if "tarifs.html" not in (here / "index.html").read_text(encoding="utf-8"): errors.append("plus de lien depuis l'accueil")
r = subprocess.run([sys.executable, str(here / "check.py")], capture_output=True, text=True)
if r.returncode: errors.append("check.py en échec : " + r.stdout.strip())
print("\n".join(errors) or "OK"); sys.exit(1 if errors else 0)
