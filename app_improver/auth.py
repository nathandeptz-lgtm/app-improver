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
            await page.goto(cfg.url.rstrip("/") + "/" + spec.get("page", "/").lstrip("/"),
                            wait_until="networkidle", timeout=60_000)
            for step in spec.get("steps", []):
                if "fill" in step:
                    await page.locator(step["fill"]).first.fill(_value(step.get("text", "")), timeout=10_000)
                elif "click" in step:
                    await page.locator(step["click"]).first.click(timeout=10_000)
                await page.wait_for_load_state("networkidle")
            if spec.get("success"):
                await page.locator(spec["success"]).first.wait_for(timeout=15_000)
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
