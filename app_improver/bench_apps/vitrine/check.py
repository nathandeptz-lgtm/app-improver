"""Le contenu et les fonctions du site doivent survivre aux optimisations."""
import sys
from pathlib import Path
here = Path(__file__).parent
txt = {p.name: p.read_text(encoding="utf-8") for p in here.glob("*.html")}
allt = "\n".join(txt.values()) + "".join(p.read_text(encoding="utf-8") for p in here.glob("*.js"))
errors = []
for t in ("studio de design web à Lyon", "Site vitrine", "Boutique en ligne", "Refonte et audit",
          "nous répondons sous 48 heures", "12 rue de la République"):
    if t not in allt:
        errors.append(f"contenu disparu : {t}")
for f in ("index.html", "services.html", "contact.html"):
    if f not in txt:
        errors.append(f"page supprimée : {f}")
if "type=\"email\"" not in txt.get("contact.html", ""):
    errors.append("formulaire de contact disparu")
print("\n".join(errors) or "OK"); sys.exit(1 if errors else 0)
