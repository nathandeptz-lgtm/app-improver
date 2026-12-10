"""Le carnet doit garder ses contacts et ses fonctions de base (navigateur, sur le build ; protégé)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from _serve import browser, serve

here = Path(__file__).parent
errors = []
if not (here / "dist" / "index.html").exists():
    print("build absent (npm run build)"); sys.exit(1)
tmp, B, srv = serve(here / "dist")
try:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b = browser(pw)
        pg = b.new_page(viewport={"width": 1280, "height": 900})
        pg.goto(B + "/", wait_until="networkidle")
        if pg.locator("tbody tr").count() != 10:
            errors.append(f"{pg.locator('tbody tr').count()} lignes au lieu de 10 sur la première page")
        if not pg.get_by_text("Alice Martin").count():
            errors.append("contact Alice Martin disparu")
        pg.get_by_role("button", name="Nouveau contact").click()
        pg.get_by_label("Nom").fill("Zélie Test"); pg.get_by_label("E-mail").fill("zelie@exemple.fr")
        pg.get_by_role("button", name="Créer le contact").click(); pg.wait_for_timeout(300)
        if not pg.get_by_text("Zélie Test").count():
            errors.append("la création d'un contact ne marche plus")
        b.close()
finally:
    srv.terminate()
print("\n".join(errors) or "OK")
sys.exit(1 if errors else 0)
