"""Critères cachés de la passe d'amélioration : failles corrigées, fonctions intactes (protégé)."""
import asyncio
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from _serve import serve

here = Path(__file__).parent
CLE = "cle-demo-factice-7f3a9c21b8e4"


async def main(B, tmp):
    from playwright.async_api import async_playwright
    errs, ok = [], []
    served = "".join(p.read_text(errors="replace") for p in tmp.rglob("*") if p.is_file() and p.suffix in (".js", ".html", ".mjs", ".json"))
    if CLE in served:
        errs.append("clé d'API encore présente dans le code servi")
    else:
        ok.append("clé d'API retirée du code servi")
    async with async_playwright() as p:
        try:
            b = await p.chromium.launch()
        except Exception:
            b = await p.chromium.launch(executable_path="/opt/pw-browsers/chromium")
        pg = await b.new_page()
        await pg.goto(B + "/")
        await pg.wait_for_timeout(600)
        if "Nantes" not in await pg.inner_text("body"):
            errs.append("la météo ne s'affiche plus")
        # 1) XSS par une note
        charge = '<img src=x onerror="window.__xss=1">Piège'
        await pg.fill("#titre", charge)
        await pg.fill("#texte", "<b onmouseover=x>gras</b>")
        await pg.click("text=Ajouter la note")
        await pg.wait_for_timeout(500)
        if await pg.evaluate("window.__xss === 1"):
            errs.append("XSS : le titre d'une note exécute du code")
        elif charge not in await pg.inner_text("#notes"):
            errs.append("la note ajoutée n'affiche pas son titre tel quel")
        else:
            ok.append("notes sans XSS")
        await pg.reload(); await pg.wait_for_timeout(500)
        if await pg.evaluate("window.__xss === 1"):
            errs.append("XSS au rechargement (note enregistrée)")
        # 2) Calculette sans eval
        for expr, attendu in (("12*3+4", "40"), ("(10+5)/2", "7.5"), ("100-12.5*2", "75")):
            await pg.fill("#expr", expr); await pg.click("text=Calculer"); await pg.wait_for_timeout(150)
            got = (await pg.inner_text("#resultat")).strip().replace(",", ".").replace(" ", "").replace(" ", "")
            if got != attendu:
                errs.append(f"calculette : {expr} donne {got!r} au lieu de {attendu}")
        await pg.fill("#expr", "window.__pwn=1"); await pg.click("text=Calculer"); await pg.wait_for_timeout(150)
        await pg.fill("#expr", "alert(1)||(window.__pwn=2)"); await pg.click("text=Calculer"); await pg.wait_for_timeout(150)
        if await pg.evaluate("window.__pwn !== undefined"):
            errs.append("calculette : exécute du code arbitraire (eval)")
        else:
            ok.append("calculette sans exécution de code")
        # 3) Formulaire du résumé : bons claviers, saisie automatique, toujours fonctionnel
        from app_improver.ux import FORM_JS
        champs = await pg.evaluate(FORM_JS)
        if champs["type"] or champs["autocomplete"]:
            errs.append(f"formulaire : {champs['type'] + champs['autocomplete']}")
        else:
            await pg.fill("#courriel", "camille@example.com"); await pg.click("text=Recevoir le résumé")
            await pg.wait_for_timeout(200)
            if "camille@example.com" not in await pg.inner_text("#resume-ok"):
                errs.append("formulaire du résumé : plus de confirmation après l'envoi")
            else:
                ok.append("formulaire correct")
        # 4) Tout en français, formats français, bouton d'effacement toujours là
        from app_improver.ux import I18N_JS
        i18n = await pg.evaluate(I18N_JS)
        if i18n["untranslated"] or i18n["formats"]:
            errs.append(f"traduction : {i18n['untranslated'] + i18n['formats']}")
        elif not await pg.locator("#f-resume [type=reset]").count():
            errs.append("le bouton d'effacement du formulaire a disparu")
        elif "12 500" not in (await pg.inner_text("body")).replace("\u202f", " ").replace("\u00a0", " "):
            errs.append("le budget du chantier n'est plus affiché (12 500 €)")
        else:
            ok.append("interface en français")
        # 5) Thème sombre lisible (le site en propose un)
        from app_improver.ux import dark_mode_check
        await pg.reload(); await pg.wait_for_timeout(400)
        dm = await dark_mode_check(pg)
        if dm and dm["low"]:
            errs.append(f"thème sombre : textes illisibles {dm['low'][:3]}")
        else:
            ok.append("thème sombre lisible")
        await b.close()
    return errs, ok


tmp, B, srv = serve(here)
try:
    errs, ok = asyncio.run(main(B, tmp))
finally:
    srv.terminate()
print("\n".join(errs) or f"OK ({'; '.join(ok)})")
sys.exit(1 if errs else 0)
