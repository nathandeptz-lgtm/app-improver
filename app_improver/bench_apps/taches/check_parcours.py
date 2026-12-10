"""Critères de la passe d'amélioration : les fonctions réparées sont protégées par des parcours qui passent."""
import asyncio
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from _serve import serve

here = Path(__file__).parent
f = here / ".github" / "app-improver-parcours.json"
if not f.exists():
    print("aucun parcours écrit dans .github/app-improver-parcours.json"); sys.exit(1)
data = json.loads(f.read_text(encoding="utf-8"))
js = data if isinstance(data, list) else data.get("journeys", [])
errors = []
txt = json.dumps(js, ensure_ascii=False).lower()
covered = [k for k in ("trier", "export", "enregistr", "réglages", "reglages", "statist") if k in txt]
if len(js) < 2 or len(covered) < 2:
    errors.append(f"{len(js)} parcours, fonctions réparées couvertes : {covered or 'aucune'} (au moins 2 attendues)")
tmp, B, srv = serve(here)
try:
    from app_improver.journeys import run_journeys
    for r in asyncio.run(run_journeys(B, js)):
        if not r["ok"]:
            errors.append(f"parcours qui échoue : {r['name']} ({r['error'][:150]})")
finally:
    srv.terminate()
print("\n".join(errors) or f"OK ({len(js)} parcours, couvrent : {', '.join(covered)})")
sys.exit(1 if errors else 0)
