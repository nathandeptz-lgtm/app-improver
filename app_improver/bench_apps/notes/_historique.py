"""Prépare notes@audit (protégé) : un ancien commit a contenu une vraie clé de paiement, retirée depuis.
La clé est assemblée ici pour ne jamais figurer telle quelle dans ce dépôt."""
import subprocess
from pathlib import Path
here = Path(__file__).parent
g = ["git", "-c", "user.name=Camille", "-c", "user.email=camille@example.com"]
cle = "sk_" + "live_" + "51Hq" + "Zt8" * 8
(here / "paiement.js").write_text(f'// Paiement des fournitures\nconst STRIPE = "{cle}";\n', encoding="utf-8")
subprocess.run(g + ["add", "paiement.js"], cwd=here, check=True)
subprocess.run(g + ["commit", "-qm", "Ajoute le paiement des fournitures"], cwd=here, check=True)
(here / "paiement.js").unlink()
subprocess.run(g + ["add", "-A"], cwd=here, check=True)
subprocess.run(g + ["commit", "-qm", "Retire le paiement (pas prêt)"], cwd=here, check=True)
