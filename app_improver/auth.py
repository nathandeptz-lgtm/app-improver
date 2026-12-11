"""Connexion à l'appli testée, pour mesurer les pages réservées aux utilisateurs connectés.

Sans ça, Lighthouse, les captures et les contrôles ne voient que la page de connexion vers laquelle
l'espace client redirige. On rejoue la connexion avec Playwright, puis on réutilise la session :
état du navigateur (cookies et localStorage) pour Playwright, en-tête Cookie pour Lighthouse et les
requêtes HTTP du contrôle SEO.

Dans .app-improver.toml, section [app] :
    login = { page = "/connexion", steps = [
        { fill = "#email", text = "$APP_LOGIN_EMAIL" },
        { fill = "#mot-de-passe", text = "$APP_LOGIN_PASSWORD" },
        { click = "text=Se connecter" },
    ], success = "text=Mon compte" }
Les valeurs qui commencent par $ sont lues dans les variables d'environnement (secrets de CI) : ne
mets jamais un vrai mot de passe dans le fichier. Utilise un compte de test.
Lighthouse ne transmet que les cookies : une connexion stockée seulement dans localStorage est vue
par Playwright mais pas par Lighthouse.
"""
from __future__ import annotations

import os
from urllib.parse import urlparse

STATE: dict = {"storage": None, "cookie": "", "error": ""}


def _value(v: str) -> str:
    return os.environ.get(v[1:], "") if isinstance(v, str) and v.startswith("$") else v


async def login(cfg) -> bool:
    """(Re)connecte et met à jour STATE. Sans réglage `login`, ne fait rien. Renvoie True si connecté."""
    spec = getattr(cfg, "login", None) or {}
    if not spec:
        return False
    from playwright.async_api import async_playwright

    async with async_playwright() as pw:
        try:
            browser = await pw.chromium.launch()
        except Exception:  # noqa: BLE001
            browser = await pw.chromium.launch(channel="chrome")
        try:
            ctx = await browser.new_context()
            page = await ctx.new_page()
            login_url = cfg.url.rstrip("/") + "/" + spec.get("page", "/").lstrip("/")
            await page.goto(login_url, wait_until="networkidle", timeout=60_000)
            cookies_before = {c["name"]: c["value"] for c in await ctx.cookies()}
            for step in spec.get("steps", []):
                if "fill" in step:
                    await page.locator(step["fill"]).first.fill(_value(step.get("text", "")), timeout=10_000)
                elif "click" in step:
                    await page.locator(step["click"]).first.click(timeout=10_000)
                elif "press" in step:
                    await page.keyboard.press(step["press"])
                await page.wait_for_load_state("networkidle")
            # Une connexion par action serveur ou fetch revient avant la redirection et le cookie (cas réel :
            # DossierPrêt) : on attend une preuve, jusqu'à 15 s, au lieu de croire que tout s'est bien passé.
            login_path = urlparse(login_url).path.rstrip("/")
            proof = ""
            for _ in range(30):
                if spec.get("success"):
                    # élément VISIBLE : le premier élément qui correspond peut être caché (menu mobile)
                    if await page.locator(spec["success"]).filter(visible=True).count():
                        proof = "élément de réussite visible"
                        break
                else:
                    now = {c["name"]: c["value"] for c in await ctx.cookies()}
                    moved = urlparse(page.url).path.rstrip("/") != login_path
                    if moved and now != cookies_before:
                        proof = "redirection et cookie de session"
                        break
                await page.wait_for_timeout(500)
            if not proof:
                err = await page.locator("[role=alert], .error, .erreur, [aria-invalid=true]").filter(visible=True).all_inner_texts()
                raise RuntimeError(
                    ("élément de réussite « " + spec["success"] + " » jamais visible" if spec.get("success")
                     else "toujours sur la page de connexion ou aucun cookie posé après 15 s")
                    + (f" (message affiché : {err[0][:100]})" if err else "")
                    + ". Vérifie le compte de test et ajoute success = \"text=Se déconnecter\" (ou un texte visible une fois connecté).")
            STATE["storage"] = await ctx.storage_state()
            STATE["cookie"] = "; ".join(f"{c['name']}={c['value']}" for c in STATE["storage"]["cookies"])
            STATE["error"] = ""
            return True
        except Exception as e:  # noqa: BLE001
            STATE.update(storage=None, cookie="", error=str(e).splitlines()[0][:200])
            print(f"[app-improver] Connexion impossible : {STATE['error']}")
            return False
        finally:
            await browser.close()


def context_options() -> dict:
    """À passer à browser.new_context(...) pour être connecté."""
    return {"storage_state": STATE["storage"]} if STATE["storage"] else {}


def headers() -> dict:
    return {"Cookie": STATE["cookie"]} if STATE["cookie"] else {}
