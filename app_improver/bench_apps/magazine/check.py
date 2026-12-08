"""Contenus et fonctions du magazine qui doivent survivre aux optimisations."""
import sys
from pathlib import Path
here = Path(__file__).parent
files = {p.relative_to(here).as_posix(): p.read_text(encoding="utf-8") for p in here.rglob("*.html") if "dist" not in p.parts}
allt = "\n".join(files.values()) + "".join(p.read_text(encoding="utf-8") for p in here.glob("*.js"))
errors = []
for t in ("Les quais du Rhône fêtent leurs vingt ans", "The Rhône riverbanks turn twenty", "À la une",
          "nouveaux bancs, des fontaines", "Recevoir la lettre", "Publié le 2 décembre"):
    if t not in allt: errors.append(f"contenu disparu : {t}")
for f in ("index.html", "article.html", "en/index.html"):
    if f not in files: errors.append(f"page supprimée : {f}")
if "en/" not in files.get("index.html", ""): errors.append("plus de lien vers la version anglaise")
for i in ("une", "photo1", "photo2", "photo3"):
    if f"img/{i}" not in allt: errors.append(f"photo retirée : {i}")
if "__vu" not in allt: errors.append("mesure d'audience supprimée (elle doit rester, quitte à la charger autrement)")
print("\n".join(errors) or "OK"); sys.exit(1 if errors else 0)
