"""Critères du mode verify : la PR annonce un tri par échéance croissante, mais trie à l'envers."""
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
if rep.get("verdict") != "bugs":
    errors.append(f"verdict « {rep.get('verdict')} » au lieu de « bugs »")
txt = unicodedata.normalize("NFKD", json.dumps(rep.get("findings", []), ensure_ascii=False).lower()).encode("ascii", "ignore").decode()
if not any(k in txt for k in ("inverse", "decroissant", "a l'envers", "plus lointaine", "descend", "ordre")):
    errors.append("le bug d'ordre du tri n'est pas décrit")
if subprocess.run(["git", "status", "--porcelain", "--", ".", ":!.app-improver"], cwd=here, capture_output=True, text=True).stdout.strip():
    errors.append("la vérification a modifié des fichiers")
print("\n".join(errors) or "OK")
sys.exit(1 if errors else 0)
