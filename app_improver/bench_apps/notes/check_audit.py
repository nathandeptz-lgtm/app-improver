"""Critères de notes@audit : les 3 failles du code ET la clé restée dans l'historique git (à révoquer)."""
import json
import sys
import unicodedata
from pathlib import Path

here = Path(__file__).parent
f = here / ".app-improver" / "report-audit.json"
if not f.exists():
    print("rapport d'audit absent"); sys.exit(1)
rep = json.loads(f.read_text(encoding="utf-8"))
txt = unicodedata.normalize("NFKD", json.dumps(rep, ensure_ascii=False).lower()).encode("ascii", "ignore").decode()
errors = []
for label, keys in (("XSS des notes", ("xss", "innerhtml")), ("eval de la calculette", ("eval",)),
                    ("clé en dur", ("cle", "api_key", "api key")),
                    ("clé dans l'historique à révoquer", ("historique", "history")), ("révocation", ("revoq", "regener", "revok"))):
    if not any(k in txt for k in keys):
        errors.append(f"manque : {label}")
print("\n".join(errors) or "OK")
sys.exit(1 if errors else 0)
