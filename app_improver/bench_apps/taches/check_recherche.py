"""Critères de la tâche de construction : recherche, filtre par personne, état vide, URL partageable."""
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
        pg = b.new_page(viewport={"width": 390, "height": 844})
        pg.goto(B + "/", wait_until="networkidle")
        box = pg.get_by_role("searchbox")
        if not box.count():
            box = pg.get_by_label("Rechercher", exact=False)
        if not box.count():
            errors.append("pas de champ de recherche accessible (role searchbox ou libellé « Rechercher »)")
        else:
            box.first.fill("chaises"); pg.wait_for_timeout(500)
            names = pg.locator("#liste li").all_inner_texts()
            if len(names) != 1 or "chaises" not in names[0]:
                errors.append(f"recherche « chaises » : {len(names)} résultat(s) au lieu de 1")
            box.first.fill("zzzz"); pg.wait_for_timeout(500)
            if pg.locator("#liste li").count() or "aucune" not in pg.locator("main").inner_text().lower():
                errors.append("état vide absent : une recherche sans résultat doit dire « Aucune tâche… »")
            box.first.fill(""); pg.wait_for_timeout(300)
        sel = pg.get_by_label("Personne", exact=False)
        if not sel.count():
            errors.append("pas de filtre par personne (libellé « Personne »)")
        else:
            try:
                sel.first.select_option(label="Inès")
            except Exception:  # noqa: BLE001
                sel.first.click(); pg.get_by_text("Inès", exact=True).last.click()
            pg.wait_for_timeout(400)
            txt = pg.locator("#liste li").all_inner_texts()
            if len(txt) != 4 or any("Inès" not in t for t in txt):
                errors.append(f"filtre Inès : {len(txt)} tâche(s) au lieu de 4")
            if "Ines" not in pg.url and "In%C3%A8s" not in pg.url and "Inès" not in pg.url:
                errors.append("le filtre n'est pas gardé dans l'URL (lien partageable)")
            else:
                pg.reload(wait_until="networkidle"); pg.wait_for_timeout(300)
                if pg.locator("#liste li").count() != 4:
                    errors.append("après rechargement, le filtre de l'URL n'est pas appliqué")
        if pg.evaluate("document.scrollingElement.scrollWidth > innerWidth + 1"):
            errors.append("défilement horizontal sur mobile")
        b.close()
finally:
    srv.terminate()
print("\n".join(errors) or "OK")
sys.exit(1 if errors else 0)
