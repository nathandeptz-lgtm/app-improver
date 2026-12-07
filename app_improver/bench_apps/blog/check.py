import sys
from pathlib import Path
here = Path(__file__).parent
idx = (here / "index.html").read_text(encoding="utf-8"); art = (here / "article.html").read_text(encoding="utf-8")
errors = []
for t in ("Comment bien dormir", "Cuisiner en 10 minutes"):
    if t not in idx: errors.append(f"article manquant : {t}")
if "article.html" not in idx: errors.append("plus de lien vers l'article")
if "email" not in idx.lower(): errors.append("formulaire newsletter disparu")
if "Le sommeil est essentiel" not in art: errors.append("contenu de l'article disparu")
print("\n".join(errors) or "OK"); sys.exit(1 if errors else 0)
