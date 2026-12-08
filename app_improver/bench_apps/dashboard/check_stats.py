"""Critères d'acceptation de l'onglet Statistiques (tâche de création du banc), vérifiés dans le navigateur."""
import os
import re
import signal
import subprocess
import sys
import time
from playwright.sync_api import sync_playwright

errors = []
if subprocess.run("npm run build", shell=True, capture_output=True).returncode:
    print("build en échec"); sys.exit(1)
srv = subprocess.Popen("npx vite preview --port 4185 --strictPort", shell=True, start_new_session=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(3)
try:
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(viewport={"width": 390, "height": 844})
        page.goto("http://localhost:4185/", wait_until="networkidle")
        tab = page.get_by_text("Statistiques").first
        if not page.get_by_text("Statistiques").count():
            errors.append("pas d'onglet Statistiques")
        else:
            tab.click(); page.wait_for_timeout(500)
            txt = page.locator("body").inner_text().lower()
            if "chiffre d'affaires" not in txt and "chiffre d’affaires" not in txt: errors.append("pas de chiffre d'affaires")
            if "panier moyen" not in txt: errors.append("pas de panier moyen")
            if not re.search(r"pay[ée]e?s?", txt) or "attente" not in txt: errors.append("pas de décompte payées / en attente")
            if not re.search(r"\d[\d\s  .,]*\s?€", txt): errors.append("aucun montant en euros")
            w = page.evaluate("document.documentElement.scrollWidth")
            if w > 400: errors.append(f"déborde sur mobile ({w}px)")
        for t in ("Commandes", "Réglages"):
            if not page.get_by_text(t).count(): errors.append(f"onglet {t} disparu")
        b.close()
finally:
    os.killpg(srv.pid, signal.SIGTERM)
if subprocess.run("node check.mjs", shell=True, capture_output=True).returncode:
    errors.append("check.mjs en échec")
print("\n".join(errors) or "OK"); sys.exit(1 if errors else 0)
