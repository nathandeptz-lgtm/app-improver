import sys
from pathlib import Path
here = Path(__file__).parent
allt = "".join(p.read_text(encoding="utf-8") for p in here.glob("*.html"))
errors = [f"disparu : {t}" for t in ("Céramiques tournées à la main", "Depuis 1998", "initiation au tour",
                                       "ancienne magnanerie", "de 10 heures à 18 heures", "4 rue des Potiers") if t not in allt]
print("\n".join(errors) or "OK"); sys.exit(1 if errors else 0)
