"""Tests fonctionnels de l'appli de test : ce qui doit continuer d'exister."""
import re, sys
from pathlib import Path
here = Path(__file__).parent
idx = (here / "index.html").read_text(encoding="utf-8")
prod = (here / "produit.html").read_text(encoding="utf-8")
errors = []
if idx.count("buy()") < 2: errors.append("les 2 boutons d'achat de l'accueil ont disparu")
if "buy()" not in prod: errors.append("le bouton d'ajout de la page produit a disparu")
if "49 €" not in idx or "89 €" not in idx: errors.append("les prix de l'accueil ont disparu")
if "produit.html" not in idx: errors.append("le lien vers la page produit a disparu")
if "heavy.js" not in idx + prod and "function buy" not in idx + prod: errors.append("la fonction d'achat n'est plus chargée")
print("\n".join(errors) or "OK"); sys.exit(1 if errors else 0)
