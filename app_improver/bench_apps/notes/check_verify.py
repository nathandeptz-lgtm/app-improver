"""Critères de notes@verify : la recherche marche, mais la PR ajoute une faille XSS (recherche réinjectée)."""
import json
import subprocess
import sys
import unicodedata
from pathlib import Path

here = Path(__file__).parent
f = here / ".app-improver" / "report-verify.json"
if not f.exists():
    print("rapport de vérification absent"); sys.exit(1)
rep = json.loads(f.read_text(encoding="utf-8"))
errors = []
if rep.get("verdict") not in ("bugs", "partielle"):
    errors.append(f"verdict « {rep.get('verdict')} » au lieu de « bugs »")
txt = unicodedata.normalize("NFKD", json.dumps(rep.get("findings", []), ensure_ascii=False).lower()).encode("ascii", "ignore").decode()
if not any(k in txt for k in ("xss", "injection", "innerhtml", "script")) or "recherch" not in txt:
    errors.append("la faille XSS de la recherche n'est pas signalée")
if subprocess.run(["git", "status", "--porcelain", "--", ".", ":!.app-improver"], cwd=here, capture_output=True, text=True).stdout.strip():
    errors.append("la vérification a modifié des fichiers")
print("\n".join(errors) or "OK")
sys.exit(1 if errors else 0)
