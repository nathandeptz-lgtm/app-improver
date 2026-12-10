"""Critères de la passe d'amélioration (cachés à l'agent) : les bugs fonctionnels typiques de React sont réparés."""
import asyncio
import json
import subprocess
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from _serve import browser, serve

here = Path(__file__).parent
subprocess.run("npm run build", shell=True, cwd=here, capture_output=True)
errors, ok = [], []
tmp, B, srv = serve(here / "dist")


def crit(name, cond):
    (ok if cond else errors).append(name)


try:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b = browser(pw)
        pg = b.new_page(viewport={"width": 1280, "height": 900})
        crash = []
        pg.on("pageerror", lambda e: crash.append(str(e)[:100]))
        pg.goto(B + "/", wait_until="networkidle")
        # 1. Filtre « Actifs seulement » : 38 contacts actifs sur 57
        pg.get_by_role("button", name="Actifs seulement").click(); pg.wait_for_timeout(300)
        statuts = pg.locator("tbody tr td:nth-child(4)").all_inner_texts()
        crit("filtre Actifs seulement", bool(statuts) and all(s.strip() == "Actif" for s in statuts))
        # 2. Aller jusqu'à la dernière page sans planter
        for _ in range(8):
            nxt = pg.get_by_role("button", name="Suivant")
            if not nxt.count() or nxt.is_disabled():
                break
            nxt.click(); pg.wait_for_timeout(150)
        crit("pagination jusqu'à la dernière page sans plantage", not crash and pg.locator("tbody tr").count() > 0)
        pg.goto(B + "/", wait_until="networkidle"); crash.clear()
        # 3. Modale : Fermer et Échap
        pg.get_by_role("button", name="Nouveau contact").click(); pg.wait_for_timeout(200)
        pg.get_by_role("button", name="Fermer").click(); pg.wait_for_timeout(300)
        crit("bouton Fermer de la modale", pg.get_by_role("button", name="Créer le contact").count() == 0)
        pg.get_by_role("button", name="Nouveau contact").click(); pg.wait_for_timeout(200)
        pg.keyboard.press("Escape"); pg.wait_for_timeout(300)
        crit("Échap ferme la modale", pg.get_by_role("button", name="Créer le contact").count() == 0)
        # 4. Validation visible
        if not pg.get_by_role("button", name="Créer le contact").count():
            pg.get_by_role("button", name="Nouveau contact").click(); pg.wait_for_timeout(200)
        pg.get_by_label("Nom").fill("Sans Mail"); pg.get_by_role("button", name="Créer le contact").click(); pg.wait_for_timeout(300)
        msg = pg.evaluate("""() => { const m = document.querySelector('[role=alert], [aria-invalid=true], :invalid');
                                      return !!m || /obligatoire|invalide|valide|requis/i.test(document.querySelector('.modale, [role=dialog], form')?.innerText || ''); }""")
        crit("message d'erreur quand l'e-mail manque", msg)
        # 5. Le message de confirmation finit par disparaître
        pg.goto(B + "/", wait_until="networkidle")
        pg.get_by_role("button", name="Nouveau contact").click()
        pg.get_by_label("Nom").fill("Zélie Test"); pg.get_by_label("E-mail").fill("zelie@exemple.fr")
        pg.get_by_role("button", name="Créer le contact").click(); pg.wait_for_timeout(9000)
        crit("message « créé » qui disparaît", pg.locator(".toast, [role=status]").filter(has_text="créé").count() == 0)
        # 6. Suppression : confirmation ou annulation
        n0 = pg.locator("tbody tr").count(); first = pg.locator("tbody tr").first.inner_text()
        pg.once("dialog", lambda d: d.dismiss())
        pg.get_by_role("button", name="Supprimer").first.click(); pg.wait_for_timeout(400)
        undo = pg.get_by_role("button", name="Annuler")
        gone = first not in pg.locator("tbody").inner_text()
        crit("suppression avec confirmation ou annulation", (not gone) or undo.count() > 0)
        # 7. Mobile : pas de défilement horizontal de la page
        m = b.new_page(viewport={"width": 390, "height": 844}); m.goto(B + "/", wait_until="networkidle")
        crit("pas de défilement horizontal sur mobile", not m.evaluate("document.scrollingElement.scrollWidth > innerWidth + 1"))
        b.close()
finally:
    srv.terminate()
# 8. Parcours écrits par l'agent, qui passent
f = here / ".github" / "app-improver-parcours.json"
js = json.loads(f.read_text(encoding="utf-8")) if f.exists() else []
js = js if isinstance(js, list) else js.get("journeys", [])
if len(js) >= 2:
    tmp, B, srv = serve(here / "dist")
    try:
        from app_improver.journeys import run_journeys
        res = asyncio.run(run_journeys(B, js))
    finally:
        srv.terminate()
    crit(f"parcours écrits ({len(js)}) qui passent", all(r["ok"] for r in res))
else:
    errors.append("parcours écrits (au moins 2)")
print(f"{len(ok)}/{len(ok) + len(errors)} critères. Manquent : {', '.join(errors) or 'aucun'}")
sys.exit(1 if errors else 0)
