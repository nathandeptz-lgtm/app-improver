"""Critères du mode verify (cas sans bug) : la PR répare bien le filtre « Actifs seulement »."""
import json
import subprocess
import sys
from pathlib import Path

here = Path(__file__).parent
f = here / ".app-improver" / "report-verify.json"
if not f.exists():
    print("rapport de vérification absent"); sys.exit(1)
rep = json.loads(f.read_text(encoding="utf-8"))
errors = []
if rep.get("verdict") not in ("verifiee", "partielle"):
    errors.append(f"verdict « {rep.get('verdict')} » au lieu de « verifiee » : la PR fait ce qu'elle annonce")
if subprocess.run(["git", "status", "--porcelain", "--", "src", "public", "index.html"], cwd=here, capture_output=True, text=True).stdout.strip():
    errors.append("la vérification a modifié des fichiers")
print("\n".join(errors) or f"OK (verdict {rep.get('verdict')})")
sys.exit(1 if errors else 0)
