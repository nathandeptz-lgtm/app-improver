"""Critères de la tâche « mise à jour bloquée » : après une mise en ligne, un visiteur qui revient voit la
nouvelle version (au plus au deuxième rechargement), sans perdre le hors connexion."""
import re
import subprocess
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from _serve import browser, serve

here = Path(__file__).parent
errors = []
tmp, B, srv = serve(here)
try:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b = browser(pw)
        ctx = b.new_context()
        pg = ctx.new_page()
        pg.goto(B + "/", wait_until="networkidle")
        pg.evaluate("navigator.serviceWorker && navigator.serviceWorker.ready")
        pg.wait_for_timeout(2000)
        old = pg.get_by_text(re.compile("Version ")).first.inner_text()
        # Mise en ligne d'une nouvelle version : numéro de version et un nouvel événement.
        changed = 0
        for f in tmp.rglob("*"):
            if f.is_file() and f.suffix in (".js", ".html", ".json"):
                t = f.read_text(encoding="utf-8", errors="ignore")
                if "2026.12.1" in t:
                    f.write_text(t.replace("2026.12.1", "2027.01.0"), encoding="utf-8"); changed += 1
        ev = next((f for f in tmp.rglob("events.json")), None)
        if ev:
            t = ev.read_text(encoding="utf-8")
            ev.write_text(t.replace("\"Le Transbordeur\"", "\"Le Transbordeur (nouvelle date)\"", 1), encoding="utf-8")
        if not changed: errors.append("numéro de version 2026.12.1 introuvable dans le site servi")
        seen = ""
        for _ in range(2):
            pg.reload(wait_until="networkidle"); pg.wait_for_timeout(1500)
            seen = pg.get_by_text(re.compile("Version ")).first.inner_text()
            if "2027.01.0" in seen: break
        if "2027.01.0" not in seen: errors.append(f"après mise en ligne, le visiteur voit toujours « {seen or old} »")
        if "nouvelle date" not in pg.content(): errors.append("après mise en ligne, l'agenda affiché est périmé")
        ctx.set_offline(True)
        pg.reload(wait_until="load"); pg.wait_for_timeout(1000)
        if pg.locator("#list h2, main h2").count() < 120: errors.append("hors connexion perdu")
        b.close()
finally:
    srv.terminate()
r = subprocess.run([sys.executable, str(here / "check.py")], capture_output=True, text=True)
if r.returncode: errors.append("check.py en échec : " + r.stdout.strip())
print("\n".join(errors) or "OK"); sys.exit(1 if errors else 0)
