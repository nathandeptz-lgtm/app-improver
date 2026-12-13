"""Erreurs vues en production, sans IA : ce que les vrais visiteurs rencontrent.

- Sentry (si SENTRY_AUTH_TOKEN, SENTRY_ORG et SENTRY_PROJECT sont définis) : les erreurs non résolues des
  14 derniers jours, les plus fréquentes d'abord, avec le nombre de personnes touchées et l'endroit du code
  (fichier:ligne de l'appli dans la dernière trace).
- Sinon, si une adresse publique est configurée : chaque page de la production est ouverte (lecture seule,
  aucun clic) et ses erreurs JavaScript et requêtes en échec sont relevées.
Ces erreurs passent en tête des priorités de l'agent : elles touchent déjà des gens.
"""
from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request
from urllib.parse import urlparse


def _sentry_get(path: str) -> object:
    base = os.environ.get("SENTRY_URL", "https://sentry.io").rstrip("/")
    req = urllib.request.Request(f"{base}/api/0/{path}", headers={
        "Authorization": f"Bearer {os.environ['SENTRY_AUTH_TOKEN']}", "User-Agent": "app-improver"})
    with urllib.request.urlopen(req, timeout=20) as r:  # noqa: S310
        return json.loads(r.read().decode())


def sentry_issues(limit: int = 8) -> list[dict] | None:
    if not all(os.environ.get(k) for k in ("SENTRY_AUTH_TOKEN", "SENTRY_ORG", "SENTRY_PROJECT")):
        return None
    org, proj = os.environ["SENTRY_ORG"], os.environ["SENTRY_PROJECT"]
    q = urllib.parse.urlencode({"query": "is:unresolved", "statsPeriod": "14d", "sort": "freq", "limit": limit})
    try:
        issues = _sentry_get(f"projects/{org}/{proj}/issues/?{q}")
    except Exception as e:  # noqa: BLE001
        return [{"error": f"Sentry injoignable : {str(e)[:120]}"}]
    out = []
    for it in issues[:limit] if isinstance(issues, list) else []:
        where = it.get("culprit") or ""
        try:
            ev = _sentry_get(f"organizations/{org}/issues/{it['id']}/events/latest/")
            for entry in ev.get("entries", []):
                if entry.get("type") != "exception":
                    continue
                for val in entry.get("data", {}).get("values", []):
                    frames = [f for f in (val.get("stacktrace") or {}).get("frames", []) if f.get("inApp")]
                    if frames:
                        f = frames[-1]
                        where = f"{f.get('filename') or f.get('absPath')}:{f.get('lineNo')}" + (
                            f" ({f['function']})" if f.get("function") else "")
        except Exception:  # noqa: BLE001
            pass
        out.append({"title": it.get("title", "")[:160], "count": int(it.get("count") or 0),
                    "users": int(it.get("userCount") or 0), "where": where, "link": it.get("permalink", ""),
                    "last_seen": (it.get("lastSeen") or "")[:10]})
    return out


async def crawl_errors(production_url: str, pages: list[str]) -> list[dict] | None:
    """Erreurs JavaScript et requêtes en échec sur les pages publiques (sans clic, sans écriture)."""
    if not production_url:
        return None
    from playwright.async_api import async_playwright
    from .tools import _launch
    host = urlparse(production_url).netloc
    out = []
    async with async_playwright() as p:
        b = await _launch(p)
        ctx = await b.new_context()
        try:
            for page in pages[:8]:
                url = production_url.rstrip("/") + "/" + page.lstrip("/")
                pg = await ctx.new_page()
                errs, failed = [], []
                pg.on("pageerror", lambda e, errs=errs: errs.append(str(e).splitlines()[0][:160]))
                pg.on("response", lambda r, failed=failed: failed.append(f"{r.status} {urlparse(r.url).path}")
                      if r.status >= 400 and urlparse(r.url).netloc == host else None)
                try:
                    await pg.goto(url, wait_until="networkidle", timeout=45_000)
                    await pg.wait_for_timeout(1_500)
                except Exception as e:  # noqa: BLE001
                    errs.append(f"page inaccessible : {str(e).splitlines()[0][:120]}")
                await pg.close()
                if errs or failed:
                    out.append({"page": page, "js_errors": list(dict.fromkeys(errs))[:4],
                                "failed": list(dict.fromkeys(failed))[:4]})
        finally:
            await b.close()
    return out


async def production_errors(cfg) -> dict | None:
    s = sentry_issues()
    c = None if s else await crawl_errors(getattr(cfg, "production_url", ""), cfg.pages)
    if s is None and c is None:
        return None
    return {"sentry": s, "crawl": c}


def describe(pe: dict | None) -> str:
    if not pe:
        return ""
    lines = []
    s = [i for i in (pe.get("sentry") or []) if "error" not in i]
    if pe.get("sentry") and not s:
        lines.append(f"Erreurs de production : {pe['sentry'][0].get('error', 'aucune erreur non résolue sur 14 jours')}")
    if s:
        lines.append("Erreurs de PRODUCTION (Sentry, non résolues, 14 jours) : elles touchent déjà de vrais visiteurs, "
                     "traite-les EN PRIORITÉ (cause dans le code, correctif, test qui la reproduit) :")
        lines += [f"- {i['title']} : {i['count']} fois, {i['users']} personne(s), dernier le {i['last_seen']} ; "
                  f"code : {i['where'] or 'inconnu'}" for i in s]
        lines.append("Ne marque rien comme résolu dans Sentry : la PR le fera en étant fusionnée et déployée.")
    c = pe.get("crawl")
    if c:
        lines.append("Erreurs relevées sur le site PUBLIC (lecture seule, sans clic) : à corriger en priorité :")
        for p in c:
            lines += [f"- {p['page']} : erreur JavaScript {e}" for e in p["js_errors"]]
            lines += [f"- {p['page']} : requête en échec {f}" for f in p["failed"]]
    elif c == []:
        lines.append("Site public : aucune erreur JavaScript ni requête en échec sur les pages ouvertes.")
    return "\n".join(lines)


def render_table(pe: dict | None) -> str:
    if not pe:
        return ""
    s = [i for i in (pe.get("sentry") or []) if "error" not in i]
    c = pe.get("crawl") or []
    if not s and not c:
        return ""
    lines = ["## Erreurs en production (au départ)\n"]
    if s:
        lines.append("| Erreur (Sentry) | Fois | Personnes | Où |\n|---|---|---|---|")
        lines += [f"| [{i['title'][:80]}]({i['link']}) | {i['count']} | {i['users']} | `{i['where']}` |" for i in s]
    for p in c:
        lines += [f"- `{p['page']}` : {e}" for e in p["js_errors"] + p["failed"]]
    return "\n".join(lines) + "\n"
