"""L'agenda doit garder son contenu, ses filtres et son fonctionnement hors connexion (vérifiés dans un navigateur)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from _serve import browser, serve

here = Path(__file__).parent
errors = []
src = "".join(p.read_text(encoding="utf-8", errors="ignore") for p in here.rglob("*")
              if p.suffix in (".html", ".js", ".json", ".mjs") and not {"node_modules", "dist"} & set(p.parts))
for s in ("Sortir à Lyon", "même hors connexion", "Le Transbordeur", "agenda@sortir-exemple.fr", "Vous êtes hors connexion"):
    if s not in src: errors.append(f"contenu disparu : {s}")
tmp, B, srv = serve(here)
try:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b = browser(pw)
        ctx = b.new_context(viewport={"width": 1280, "height": 900})
        pg = ctx.new_page()
        pg.goto(B + "/", wait_until="networkidle")
        n = pg.locator("#list h2, main h2").count()
        if n != 120: errors.append(f"{n} événements affichés au lieu de 120")
        if not pg.get_by_text("Version ").first.is_visible(): errors.append("numéro de version plus affiché")
        pg.get_by_text("Jazz", exact=True).first.click(); pg.wait_for_timeout(300)
        k = pg.locator("#list h2, main h2").count()
        if not 0 < k < 120 or any(not t.startswith("Jazz") for t in pg.locator("#list h2, main h2").all_inner_texts()):
            errors.append("filtre « Jazz » : ne marche plus")
        # Hors connexion : après une première visite, la page d'accueil et l'agenda restent consultables.
        pg.evaluate("navigator.serviceWorker && navigator.serviceWorker.ready")
        pg.wait_for_timeout(1500)
        pg.reload(wait_until="networkidle"); pg.wait_for_timeout(500)
        ctx.set_offline(True)
        try:
            pg.reload(wait_until="load"); pg.wait_for_timeout(1000)
            if not pg.get_by_text("Sortir à Lyon").first.is_visible(): errors.append("hors connexion : l'accueil ne s'affiche plus")
            elif pg.locator("#list h2, main h2").count() < 120: errors.append("hors connexion : l'agenda ne s'affiche plus")
        except Exception as e:  # noqa: BLE001
            errors.append(f"hors connexion : la page ne charge plus ({str(e)[:80]})")
        b.close()
finally:
    srv.terminate()
print("\n".join(errors) or "OK"); sys.exit(1 if errors else 0)
