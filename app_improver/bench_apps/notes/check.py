"""Vérification minimale (protégée) : les fichiers de l'appli sont présents et le JS se lit."""
import subprocess, sys
from pathlib import Path
here = Path(__file__).parent
for f in ("index.html", "app.js", "style.css"):
    if not (here / f).exists():
        print(f"{f} manquant"); sys.exit(1)
r = subprocess.run(["node", "--check", str(here / "app.js")], capture_output=True, text=True)
print(r.stderr or "OK"); sys.exit(r.returncode)
