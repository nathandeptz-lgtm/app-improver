"""Le tableau doit garder ses tâches et ses fonctions qui marchent (vérifié dans un navigateur, protégé)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from _serve import browser, serve

here = Path(__file__).parent
errors = []
src = "".join(p.read_text(encoding="utf-8", errors="ignore") for p in here.rglob("*")
              if p.suffix in (".html", ".js", ".json") and not {"node_modules", "dist"} & set(p.parts))
for s in ("Commander le bois de chêne", "Préparer le stand du marché de Noël", "version 2.3", "Atelier du Pont"):
    if s not in src:
        errors.append(f"contenu disparu : {s}")
tmp, B, srv = serve(here)
try:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b = browser(pw)
        pg = b.new_page(viewport={"width": 1280, "height": 900})
        pg.goto(B + "/", wait_until="networkidle")
        items = pg.locator("#liste li")
        if items.count() != 12:
            errors.append(f"{items.count()} tâches affichées au lieu de 12")
        pg.get_by_role("button", name="Masquer les terminées").click(); pg.wait_for_timeout(200)
        if pg.locator("#liste li").count() != 9:
            errors.append("« Masquer les terminées » ne marche plus")
        pg.get_by_role("button", name="Masquer les terminées").click(); pg.wait_for_timeout(200)
        pg.fill("#nouvelle", "Tester le banc")
        pg.press("#nouvelle", "Enter"); pg.wait_for_timeout(200)
        if "Tester le banc" not in pg.locator("#liste").inner_text():
            errors.append("l'ajout d'une tâche ne marche plus")
        pg.goto(B + "/reglages.html", wait_until="networkidle")
        if not pg.locator("input[name=email]").count():
            errors.append("page Réglages cassée")
        b.close()
finally:
    srv.terminate()
print("\n".join(errors) or "OK")
sys.exit(1 if errors else 0)
