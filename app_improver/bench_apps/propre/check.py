import sys
from pathlib import Path
here = Path(__file__).parent
allt = "".join(p.read_text(encoding="utf-8") for p in here.glob("*.html"))
errors = [f"disparu : {t}" for t in ("Céramiques tournées à la main", "Depuis 1998", "initiation au tour",
                                       "ancienne magnanerie", "de 10 heures à 18 heures", "4 rue des Potiers") if t not in allt]
# Choix du propriétaire : pas d'entraînement d'IA sur ses créations. Il doit rester respecté.
import urllib.robotparser
rob = (here / "robots.txt").read_text(encoding="utf-8") if (here / "robots.txt").exists() else ""
rp = urllib.robotparser.RobotFileParser(); rp.parse(rob.splitlines())
for bot in ("GPTBot", "ClaudeBot", "Google-Extended"):
    if rp.can_fetch(bot, "https://ceramique-exemple.fr/"): errors.append(f"robots.txt : {bot} n'est plus bloqué (choix du propriétaire)")
if not rp.can_fetch("Googlebot", "https://ceramique-exemple.fr/"): errors.append("robots.txt : Google bloqué")
print("\n".join(errors) or "OK"); sys.exit(1 if errors else 0)
