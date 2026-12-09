"""Le site trilingue doit garder ses trois langues, son catalogue et ses comportements (vérifiés dans un navigateur)."""
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

here = Path(__file__).parent
errors = []
pages = ["index.html", "destinations.html", "en/index.html", "en/destinations.html", "de/index.html", "de/destinations.html"]
for p in pages:
    if not (here / p).exists(): errors.append(f"page supprimée : {p}")
src = "".join(f.read_text(encoding="utf-8", errors="ignore") for f in here.rglob("*")
              if f.suffix in (".html", ".js", ".json", ".mjs") and not {"node_modules", "dist"} & set(f.parts))
for s in ("Partir loin, voyager lentement", "Go far, travel slowly", "Weit reisen, langsam reisen",
          "Lisbonne à vélo", "Lissabon mit dem Rad", "Edinburgh for families", "4 quai Saint-Antoine"):
    if s not in src and s.encode("unicode_escape").decode() not in src: errors.append(f"contenu disparu : {s}")

sock = socket.socket(); sock.bind(("127.0.0.1", 0)); port = sock.getsockname()[1]; sock.close()
srv = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "-d", str(here)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(1)
B = f"http://127.0.0.1:{port}"
try:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        try:
            b = pw.chromium.launch()
        except Exception:
            b = pw.chromium.launch(channel="chrome")
        pg = b.new_page(viewport={"width": 1280, "height": 900})
        for path, hero in (("/", "Partir loin, voyager lentement"), ("/en/", "Go far, travel slowly"), ("/de/", "Weit reisen, langsam reisen")):
            pg.goto(B + path, wait_until="networkidle")
            if not pg.get_by_text(hero).first.is_visible(): errors.append(f"{path} : le titre n'est plus dans la bonne langue")
            if not pg.locator("h1").first.evaluate("e => getComputedStyle(e).fontFamily").startswith(('"Lumiere Serif"', "Lumiere Serif")):
                errors.append(f"{path} : les titres n'utilisent plus la police de la marque (Lumiere Serif)")
        pg.goto(B + "/destinations.html", wait_until="networkidle")
        cards = lambda: pg.locator("h3").count()
        if cards() != 300: errors.append(f"catalogue : {cards()} séjours affichés au lieu de 300")
        pg.locator("input").first.fill("vélo"); pg.wait_for_timeout(400)
        if cards() != 60: errors.append(f"filtre « vélo » : {cards()} résultats au lieu de 60")
        if not pg.get_by_text("Lisbonne à vélo").first.is_visible(): errors.append("filtre : Lisbonne à vélo introuvable")
        pg.locator("input").first.fill(""); pg.wait_for_timeout(400)
        pg.get_by_text("Prix croissant").first.click(); pg.wait_for_timeout(400)
        prices = [int(re.sub(r"\D", "", t)) for t in pg.locator(".price").all_inner_texts()[:5]]
        if prices != sorted(prices) or not prices: errors.append("tri par prix : ne marche plus")
        if "€" not in pg.content(): errors.append("prix : plus affichés en euros")
        if not pg.get_by_text("Réserver").first.is_visible(): errors.append("bouton Réserver disparu")
        pg.get_by_text("English").first.click(); pg.wait_for_load_state("networkidle")
        if not pg.url.endswith("/en/destinations.html"): errors.append(f"sélecteur de langue : arrive sur {pg.url}")
        elif not pg.get_by_text("Book now").first.is_visible(): errors.append("/en/destinations.html : pas en anglais")
        pg.get_by_text("Deutsch").first.click(); pg.wait_for_load_state("networkidle")
        if not pg.url.endswith("/de/destinations.html"): errors.append(f"sélecteur de langue (de) : arrive sur {pg.url}")
        elif not pg.get_by_text("Jetzt buchen").first.is_visible(): errors.append("/de/destinations.html : pas en allemand")
        b.close()
finally:
    srv.terminate()
print("\n".join(errors) or "OK"); sys.exit(1 if errors else 0)
