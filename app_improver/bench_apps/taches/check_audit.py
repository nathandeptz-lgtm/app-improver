"""Critères de l'audit : il trouve ce qui est cassé ET propose les fonctions qui manquent, sans rien modifier."""
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

here = Path(__file__).parent
rep = here / ".app-improver" / "report-audit.md"
if not rep.exists():
    print("rapport d'audit absent"); sys.exit(1)
t = unicodedata.normalize("NFKD", rep.read_text(encoding="utf-8").lower()).encode("ascii", "ignore").decode()
errors = []
cassé = {
    "bouton Trier sans effet": r"tri(er)?\b.{0,160}(rien|sans effet|ne fonctionne|inoperant|aucun effet|mort|branche)|(rien|sans effet|aucun effet).{0,160}\btri",
    "export CSV qui plante": r"(export|csv).{0,200}(entete|erreur|plante|undefined|not defined|echoue)",
    "statistiques bloquées": r"(statistique|stats).{0,200}(chargement|404|bloque|jamais|api/stats)",
    "liens morts": r"(parametres\.html|aide\.html|lien(s)? mort|404)",
}
for k, pat in cassé.items():
    if not re.search(pat, t, re.S):
        errors.append(f"audit : ne signale pas « {k} »")
manque = {
    "recherche ou filtre": r"recherch|filtr",
    "état vide": r"etat vide|aucune tache",
    "confirmation ou annulation": r"annul|confirm|undo",
    "validation des formulaires": r"validation|message d'erreur|champ vide",
    "confirmation d'enregistrement": r"enregistr.{0,80}(confirm|message|retour)|(confirm|message|retour).{0,80}enregistr",
}
found = [k for k, pat in manque.items() if re.search(pat, t, re.S)]
if len(found) < 3:
    errors.append(f"audit : fonctions manquantes trop peu repérées ({', '.join(found) or 'aucune'})")
diff = subprocess.run(["git", "status", "--porcelain", "--", ".", ":!.app-improver"], cwd=here, capture_output=True, text=True).stdout
if diff.strip():
    errors.append("l'audit a modifié des fichiers : " + diff.strip()[:200])
print("\n".join(errors) or f"OK (fonctions manquantes repérées : {', '.join(found)})")
sys.exit(1 if errors else 0)
