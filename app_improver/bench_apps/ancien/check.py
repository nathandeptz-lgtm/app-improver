"""Le vieux site doit garder ses pages, ses contenus et ses comportements (vérifiés dans un navigateur)."""
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

here = Path(__file__).parent
errors = []
pages = ["index.html", "menuiserie.html", "escaliers.html", "cuisines.html", "dressings.html", "realisations.html",
         "atelier.html", "contact.html"]
txt = {p: (here / p).read_text(encoding="utf-8") if (here / p).exists() else "" for p in pages}
for p, t in txt.items():
    if not t: errors.append(f"page supprimée : {p}")
    for q in pages:
        if t and q not in t and not re.search(r"<script[^>]+src=", t): errors.append(f"{p} : plus de lien vers {q}")
for s in ("Menuisiers ébénistes", "Escalier en chêne massif", "Dressing en frêne", "18 route des Creuses",
          "800 m²", "Plus de 600 chantiers"):
    if s not in "".join(txt.values()) + "".join(f.read_text(encoding="utf-8") for f in here.rglob("*.js") if "node_modules" not in f.parts and "dist" not in f.parts):
        errors.append(f"contenu disparu : {s}")
if "visites" not in "".join(f.read_text(encoding="utf-8") for f in here.rglob("*.js") if "node_modules" not in f.parts and "dist" not in f.parts) + "".join(txt.values()):
    errors.append("compteur de visites supprimé (il doit rester, quitte à le charger autrement)")

# Comportements, sur le site tel qu'il est servi.
sock = socket.socket(); sock.bind(("127.0.0.1", 0)); port = sock.getsockname()[1]; sock.close()
srv = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "-d", str(here)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(1)
try:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        try:
            b = pw.chromium.launch()
        except Exception:
            b = pw.chromium.launch(channel="chrome")
        pg = b.new_page(viewport={"width": 1280, "height": 900})
        pg.goto(f"http://127.0.0.1:{port}/index.html", wait_until="networkidle")
        first = pg.locator("text=Escalier en chêne massif")
        if not first.is_visible(): errors.append("diaporama : la première diapositive n'est pas visible")
        pg.get_by_text("Suivant").first.click(); pg.wait_for_timeout(300)
        if not pg.locator("text=Cuisine en noyer").is_visible(): errors.append("diaporama : « Suivant » ne marche plus")
        pg.goto(f"http://127.0.0.1:{port}/contact.html", wait_until="networkidle")
        pg.get_by_text("Envoyer").first.click(); pg.wait_for_timeout(300)
        if "Adresse e-mail invalide" not in pg.content(): errors.append("formulaire : plus de message d'erreur")
        champ = pg.locator("#mail, input[type=email], input[name*=mail]").first
        champ.fill("jean@exemple.fr"); pg.get_by_text("Envoyer").first.click(); pg.wait_for_timeout(300)
        if "bien été envoyée" not in pg.content(): errors.append("formulaire : plus de confirmation")
        m = b.new_page(viewport={"width": 390, "height": 844})
        m.goto(f"http://127.0.0.1:{port}/index.html", wait_until="networkidle")
        burger = m.locator("#burger, [aria-label*=enu], button:has-text('Menu')").first
        burger.click(); m.wait_for_timeout(300)
        if not m.locator("a[href='contact.html'], a[href='/contact.html'], a[href='./contact.html']").first.is_visible():
            errors.append("menu mobile : ne s'ouvre plus")
        b.close()
finally:
    srv.terminate()
print("\n".join(errors) or "OK"); sys.exit(1 if errors else 0)
