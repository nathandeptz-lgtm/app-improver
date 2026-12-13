"""Le contenu du site doit survivre aux optimisations."""
import sys
from pathlib import Path
here = Path(__file__).parent
txt = {p.name: p.read_text(encoding="utf-8") for p in here.glob("*.html")}
allt = "\n".join(txt.values())
errors = []
for t in ("Avocats en droit des affaires à Lyon", "indemnité d'éviction", "préavis d'au moins six mois",
          "450 € HT", "220 € HT de l'heure", "Maître Julien Bastide", "Sophie Laurent", "18 quai Saint-Antoine",
          "Litiges entre associés", "72 heures ouvrées"):
    if t not in allt:
        errors.append(f"contenu disparu : {t}")
for f in ("index.html", "expertises.html", "bail-commercial.html", "honoraires.html", "equipe.html", "merci.html"):
    if f not in txt:
        errors.append(f"page supprimée : {f}")
print("\n".join(errors) or "OK"); sys.exit(1 if errors else 0)
