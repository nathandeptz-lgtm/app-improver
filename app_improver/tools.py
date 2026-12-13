"""Outils sur mesure donnés à l'agent : mesurer, voir l'interface, relancer l'appli, vérifier, et
enregistrer ou annuler chaque changement (un commit par amélioration, comme Aider)."""
from __future__ import annotations

import asyncio
import base64
import json
import subprocess
from pathlib import Path
from typing import Any

from claude_agent_sdk import create_sdk_mcp_server, tool

from . import auth
from .app_runner import AppRunner, run
from .config import AppConfig
from .measure import bundle_stats, lighthouse
from .interactions import describe as inp_describe, measure_interactions as _measure_inp
from .seo import seo_audit, summary_for_agent

SERVER_NAME = "improver"
READ_ONLY_BASENAMES = ("measure_performance", "ux_check", "run_journeys", "visual_diff", "screenshot", "check_accessibility", "bundle_report", "seo_check", "measure_interactions", "web_guidance",
                       "design_profile", "run_checks", "code_scan")
TOOL_BASENAMES = READ_ONLY_BASENAMES + ("restart_app", "commit_change", "undo_last_change")
TOOL_NAMES = [f"mcp__{SERVER_NAME}__{n}" for n in TOOL_BASENAMES]
READ_ONLY_TOOL_NAMES = [f"mcp__{SERVER_NAME}__{n}" for n in READ_ONLY_BASENAMES]
AXE_URL = "https://cdn.jsdelivr.net/npm/axe-core@4/axe.min.js"
_axe_source: str | None = None


def _text(s: str) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": s}]}


def _err(s: str) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": s}], "is_error": True}


def _git(repo: Path, *args: str) -> tuple[int, str]:
    p = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True)
    return p.returncode, (p.stdout + p.stderr).strip()


def pixel_diff(a: Path, b: Path) -> float | None:
    """Part des pixels qui ont changé entre deux captures (0 à 1). None si Pillow absent."""
    try:
        from PIL import Image, ImageChops
    except ImportError:
        return None
    ia, ib = Image.open(a).convert("RGB"), Image.open(b).convert("RGB")
    if ia.size != ib.size:
        h = min(ia.height, ib.height)
        ia, ib = ia.crop((0, 0, ia.width, h)), ib.crop((0, 0, ib.width, h))
        if ia.size != ib.size:
            return 1.0
    diff = ImageChops.difference(ia, ib).convert("L").point(lambda v: 255 if v > 16 else 0)
    hist = diff.histogram()
    return hist[255] / (ia.width * ia.height)


DESIGN_JS = """
() => {
  const tally = {}; const add = (k, v) => { if (!v || v === 'none' || v === '0px' || v === 'normal'
    || v === 'rgba(0, 0, 0, 0)') return; (tally[k] ??= {}); tally[k][v] = (tally[k][v] || 0) + 1; };
  const els = [...document.querySelectorAll('body *')].filter(e => e.offsetParent !== null).slice(0, 3000);
  for (const e of els) {
    const s = getComputedStyle(e);
    add('couleurs_texte', s.color); add('couleurs_fond', s.backgroundColor);
    add('polices', s.fontFamily.split(',')[0].replace(/["']/g, '').trim());
    add('tailles_texte', s.fontSize); add('graisses', s.fontWeight);
    for (const k of ['marginTop','marginBottom','paddingTop','paddingLeft','gap']) add('espacements', s[k]);
    add('rayons', s.borderRadius); add('ombres', s.boxShadow);
  }
  const top = o => Object.entries(o || {}).sort((a, b) => b[1] - a[1]).slice(0, 12)
    .map(([v, n]) => `${v} (x${n})`);
  const vars = {};
  for (const sheet of [...document.styleSheets]) { try { for (const r of sheet.cssRules) {
    if (r.selectorText === ':root' && r.style) for (const n of r.style) if (n.startsWith('--'))
      vars[n] = r.style.getPropertyValue(n).trim(); } } catch (e) {} }
  const out = Object.fromEntries(Object.entries(tally).map(([k, v]) => [k, top(v)]));
  out.variables_css = Object.fromEntries(Object.entries(vars).slice(0, 60));
  return out;
}
"""


async def _launch(p):
    try:
        return await p.chromium.launch()
    except Exception:  # Chromium de Playwright absent : on prend Chrome installé
        import os
        path = os.environ.get("APP_IMPROVER_CHROMIUM", "/opt/pw-browsers/chromium")
        if os.path.exists(path):
            return await p.chromium.launch(executable_path=path)
        return await p.chromium.launch(channel="chrome")


def _axe_script(repo: Path) -> str:
    """axe-core : copie locale du projet si elle existe (node_modules), sinon le CDN jsDelivr."""
    global _axe_source
    if _axe_source is None:
        local = repo / "node_modules" / "axe-core" / "axe.min.js"
        if local.exists():
            _axe_source = local.read_text(encoding="utf-8")
        else:
            import urllib.request
            with urllib.request.urlopen(AXE_URL, timeout=30) as r:
                _axe_source = r.read().decode()
    return _axe_source


def make_tools(repo: Path, cfg: AppConfig, runner: AppRunner, state: dict):
    """Crée les outils. `state` garde mesures, captures et commits pour le rapport final."""
    lh_dir = repo / ".app-improver" / "lighthouse"
    shots_dir = repo / ".app-improver" / "shots"

    def page_url(page: str) -> str:
        return cfg.url.rstrip("/") + "/" + page.lstrip("/")

    @tool(
        "measure_performance",
        "Mesure une page avec Lighthouse (médiane de plusieurs passes pour lisser le bruit) : scores, "
        "Core Web Vitals, opportunités classées par gain, audits en échec, et l'écart entre passes. "
        "Un écart de score inférieur au 'spread' n'est pas un vrai gain.",
        {
            "type": "object",
            "properties": {
                "page": {"type": "string", "description": "Chemin, ex. '/' ou '/produits'"},
                "form_factor": {"type": "string", "enum": ["mobile", "desktop"]},
                "quick": {"type": "boolean", "description": "Une seule passe (exploration rapide)"},
            },
            "required": ["page"],
        },
    )
    async def measure_performance(args):
        if not runner.is_up():
            return _err(f"L'appli ne répond pas sur {cfg.url}. Appelle restart_app d'abord.")
        runs = 1 if args.get("quick") else cfg.lighthouse_runs
        try:
            summary = await lighthouse(page_url(args["page"]), args.get("form_factor", "mobile"), runs, lh_dir)
        except Exception as e:  # noqa: BLE001
            return _err(f"Lighthouse a échoué : {e}")
        summary.pop("numeric", None)
        return _text(json.dumps(summary, ensure_ascii=False, indent=1))

    @tool(
        "screenshot",
        "Capture d'écran d'une page pour juger l'interface (mise en page, hiérarchie, contraste, "
        "responsive). label='before'/'after' garde la capture pour la PR et, pour 'after', calcule "
        "la part de pixels modifiés par rapport à 'before'. Renvoie aussi les erreurs console.",
        {
            "type": "object",
            "properties": {
                "page": {"type": "string"},
                "width": {"type": "integer", "description": "390 = mobile, 1280 = desktop"},
                "full_page": {"type": "boolean"},
                "label": {"type": "string", "enum": ["before", "after", "probe"]},
            },
            "required": ["page"],
        },
    )
    async def screenshot(args):
        if not runner.is_up():
            return _err(f"L'appli ne répond pas sur {cfg.url}. Appelle restart_app d'abord.")
        try:
            from playwright.async_api import async_playwright
        except ImportError:
            return _err("Playwright n'est pas installé : pip install playwright && playwright install chromium")
        width = int(args.get("width", 1280))
        errors: list[str] = []
        async with async_playwright() as p:
            browser = await _launch(p)
            ctx = await browser.new_context(viewport={"width": width, "height": 900 if width > 600 else 844},
                                            **auth.context_options())
            pg = await ctx.new_page()
            pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            pg.on("pageerror", lambda e: errors.append(str(e)))
            await pg.goto(page_url(args["page"]), wait_until="networkidle", timeout=60_000)
            png = await pg.screenshot(full_page=bool(args.get("full_page", False)))
            # Version envoyée au modèle : une page pleine de grosses photos dépasse vite 1 Mo en PNG
            # (constaté au banc : le run du magazine a planté). JPEG, hauteur plafonnée.
            shown, mime = png, "image/png"
            if len(png) > 400_000:
                h = await pg.evaluate("document.documentElement.scrollHeight") if args.get("full_page") else 900
                shown = await pg.screenshot(type="jpeg", quality=55, full_page=False,
                                            clip={"x": 0, "y": 0, "width": width, "height": min(int(h), 4000)})
                mime = "image/jpeg"
            await browser.close()
        note = "Aucune erreur console." if not errors else "Erreurs console :\n- " + "\n- ".join(errors[:10])
        label = args.get("label", "probe")
        if label in ("before", "after"):
            shots_dir.mkdir(parents=True, exist_ok=True)
            import re as _re  # nom de fichier sûr partout (artefacts GitHub : ni ?, ni :, ni *…)
            slug = _re.sub(r"[^A-Za-z0-9._-]+", "_", args["page"].strip("/")).strip("_") or "home"
            path = shots_dir / f"{slug}-{width}-{label}.png"
            path.write_bytes(png)
            if label == "after":
                before = shots_dir / f"{slug}-{width}-before.png"
                if before.exists():
                    d = pixel_diff(before, path)
                    if d is not None:
                        note += f" Pixels modifiés vs 'before' : {d:.1%}."
                        state.setdefault("visual", {})[f"{args['page']} @{width}px"] = round(d, 4)
        return {"content": [
            {"type": "image", "data": base64.b64encode(shown).decode(), "mimeType": mime},
            {"type": "text", "text": f"Largeur {width}px. {note}"},
        ]}

    @tool(
        "check_accessibility",
        "Audit d'accessibilité complet avec axe-core (le moteur de référence, plus exhaustif que "
        "Lighthouse) : violations WCAG 2.2 A/AA classées par impact, avec les éléments fautifs, plus un "
        "parcours réel au clavier (Tab) : éléments cliquables inaccessibles, focus invisible ou masqué, piège.",
        {"type": "object", "properties": {"page": {"type": "string"}, "width": {"type": "integer"}},
         "required": ["page"]},
    )
    async def check_accessibility(args):
        if not runner.is_up():
            return _err(f"L'appli ne répond pas sur {cfg.url}. Appelle restart_app d'abord.")
        try:
            from playwright.async_api import async_playwright
            script = await asyncio.to_thread(_axe_script, repo)
        except Exception as e:  # noqa: BLE001
            return _err(f"axe-core indisponible : {e}")
        async with async_playwright() as p:
            browser = await _launch(p)
            ctx = await browser.new_context(bypass_csp=True, **auth.context_options(),
                                            viewport={"width": int(args.get("width", 1280)), "height": 900})
            pg = await ctx.new_page()
            await pg.goto(page_url(args["page"]), wait_until="networkidle", timeout=60_000)
            await pg.add_script_tag(content=script)
            res = await pg.evaluate(
                "() => axe.run(document, {runOnly: {type: 'tag', values: "
                "['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa','best-practice']}})"
            )
            try:
                from .keyboard import keyboard_audit, summary as kb_summary
                kb = await keyboard_audit(pg)
            except Exception as e:  # noqa: BLE001
                kb, kb_summary = {"error": str(e)[:120]}, (lambda k: [])
            await browser.close()
        order = {"critical": 0, "serious": 1, "moderate": 2, "minor": 3}
        viol = sorted(res["violations"], key=lambda v: order.get(v.get("impact"), 4))
        out = [{
            "id": v["id"], "impact": v.get("impact"), "help": v["help"], "count": len(v["nodes"]),
            "examples": [{"target": n["target"], "html": n["html"][:160]} for n in v["nodes"][:3]],
        } for v in viol]
        kb_issues = kb_summary(kb) if "error" not in kb else []
        state.setdefault("axe", {})[args["page"]] = len(viol) + len(kb_issues)
        return _text(json.dumps({"violations": out, "passes": len(res["passes"]),
                                 "clavier (parcours avec Tab, que axe ne fait pas)": kb_issues or kb},
                                ensure_ascii=False, indent=1))

    @tool(
        "design_profile",
        "Extrait le système de design réellement utilisé par la page (couleurs, polices, tailles de "
        "texte, espacements, rayons, ombres, avec leur fréquence) pour que tes changements restent "
        "dans le style du produit. Appelle-le avant tout changement d'interface.",
        {"type": "object", "properties": {"page": {"type": "string"}}, "required": ["page"]},
    )
    async def design_profile(args):
        if not runner.is_up():
            return _err(f"L'appli ne répond pas sur {cfg.url}. Appelle restart_app d'abord.")
        from playwright.async_api import async_playwright
        async with async_playwright() as p:
            browser = await _launch(p)
            ctx = await browser.new_context(viewport={"width": 1280, "height": 900}, **auth.context_options())
            pg = await ctx.new_page()
            await pg.goto(page_url(args["page"]), wait_until="networkidle", timeout=60_000)
            prof = await pg.evaluate(DESIGN_JS)
            await browser.close()
        return _text(json.dumps(prof, ensure_ascii=False, indent=1))

    @tool(
        "bundle_report",
        "Poids gzip du JS et du CSS du build et les plus gros fichiers. Lance d'abord restart_app "
        "(qui reconstruit) pour un chiffre à jour.",
        {"type": "object", "properties": {}},
    )
    async def bundle_report(args):
        if not cfg.dist_dir:
            return _err("dist_dir n'est pas configuré dans .app-improver.toml.")
        stats = await asyncio.to_thread(bundle_stats, repo / cfg.dist_dir)
        if stats is None:
            return _err(f"Dossier de build introuvable : {cfg.dist_dir}. Lance restart_app pour reconstruire.")
        return _text(json.dumps(stats, ensure_ascii=False, indent=1))

    @tool(
        "restart_app",
        "Reconstruit et redémarre l'appli cible (build_cmd puis start_cmd). À appeler après une "
        "modification avant de re-mesurer.",
        {"type": "object", "properties": {}},
    )
    async def restart_app(args):
        msg = await asyncio.to_thread(runner.restart)
        if runner.is_up() and cfg.login:
            msg += " Reconnecté." if await auth.login(cfg) else f" Connexion impossible : {auth.STATE['error']}"
        return _text(msg) if runner.is_up() else _err(msg)

    @tool(
        "run_checks",
        "Lance les vérifications du projet (lint, tests, build) et renvoie le résultat de chacune.",
        {"type": "object", "properties": {}},
    )
    async def run_checks(args):
        result = await asyncio.to_thread(run_all_checks, repo, cfg)
        state["checks"] = {k: v["ok"] for k, v in result.items()}
        lines = [f"## {k} : {'OK' if v['ok'] else 'ÉCHEC'}\n{v['output']}" for k, v in result.items()]
        return _text("\n\n".join(lines) or "Aucune vérification configurée.")

    @tool(
        "code_scan",
        "Analyse statique du code par Semgrep (failles XSS, eval, secrets en dur, jetons dans localStorage, "
        "règles communautaires p/javascript, p/react, p/secrets quand disponibles) et Knip (fichiers, "
        "dépendances et exports inutilisés). Sans IA. Relance-le après une correction de sécurité ou un "
        "nettoyage pour vérifier ; une nouvelle alerte haute ou moyenne bloque la PR.",
        {"type": "object", "properties": {}},
    )
    async def code_scan_tool(args):
        from .scanners import code_scan, describe as code_describe
        res = await asyncio.to_thread(code_scan, repo)
        if not res.get("semgrep") and not res.get("knip"):
            return _text("Semgrep n'est pas installé (pip install semgrep) et Knip n'a pas tourné : analyse indisponible.")
        return _text(code_describe(res, limit=40) or "Aucune alerte.")

    @tool(
        "commit_change",
        "Enregistre UNE amélioration terminée et vérifiée dans un commit dédié (un commit par "
        "amélioration, pour que les relecteurs puissent garder ou retirer chacune). Lance les "
        "vérifications d'abord ; refuse si elles échouent.",
        {
            "type": "object",
            "properties": {
                "message": {"type": "string", "description": "Message de commit court, au présent, en français"},
                "impact": {"type": "string", "description": "Gain mesuré, ex. 'LCP 4,1 s → 2,3 s'"},
            },
            "required": ["message", "impact"],
        },
    )
    async def commit_change(args):
        code, status = _git(repo, "status", "--porcelain")
        if not status:
            return _err("Rien à enregistrer : aucun fichier modifié.")
        checks = await asyncio.to_thread(run_all_checks, repo, cfg)
        failed = [k for k, v in checks.items() if not v["ok"]]
        if failed:
            out = "\n\n".join(f"## {k}\n{checks[k]['output']}" for k in failed)
            return _err(f"Vérifications en échec ({', '.join(failed)}), commit refusé. Corrige ou "
                        f"appelle undo_last_change.\n{out}")
        _git(repo, "add", "-A")
        code, out = _git(repo, "commit", "-m", f"{args['message']}\n\nImpact : {args['impact']}\n\nGénéré par App Improver.")
        if code:
            return _err(out)
        sha = _git(repo, "rev-parse", "--short", "HEAD")[1]
        state.setdefault("commits", []).append({"sha": sha, "message": args["message"], "impact": args["impact"]})
        return _text(f"Commit {sha} créé.")

    @tool(
        "seo_check",
        "Contrôle SEO technique sans IA, page par page et pour le site : titre, description, h1, "
        "canonical, noindex, rendu sans JavaScript, données structurées (validité, types qui ne donnent "
        "plus de résultat enrichi), Open Graph, hreflang, liens cassés ou non explorables, robots.txt, "
        "sitemap, doublons. Rapide : à relancer après chaque correctif SEO. C'est ce contrôle qui juge la PR.",
        {"type": "object", "properties": {"pages": {"type": "array", "items": {"type": "string"},
                                                    "description": "Par défaut, toutes les pages suivies"}}},
    )
    async def seo_check(args):
        if not runner.is_up():
            return _err(f"L'appli ne répond pas sur {cfg.url}. Appelle restart_app d'abord.")
        try:
            audit = await seo_audit(cfg.url, args.get("pages") or cfg.pages, production_url=cfg.production_url,
                                   private=bool(cfg.login))
        except Exception as e:  # noqa: BLE001
            return _err(f"Contrôle SEO impossible : {e}")
        state["seo_last"] = audit["counts"]
        return _text(summary_for_agent(audit))

    @tool(
        "measure_interactions",
        "Chronomètre les clics et saisies (INP en labo, processeur ralenti ×4) que Lighthouse ne mesure "
        "pas : boutons lents, recherche qui fige l'écran. Sans argument : les interactions déclarées pour "
        "le projet. Ou passe tes propres étapes : [{page, click}] ou [{page, type, text}] (sélecteurs "
        "Playwright : CSS, text=..., [placeholder*=...]). Bon : ≤ 200 ms.",
        {"type": "object", "properties": {"steps": {"type": "array", "items": {"type": "object"}}}},
    )
    async def measure_interactions(args):
        if not runner.is_up():
            return _err(f"L'appli ne répond pas sur {cfg.url}. Appelle restart_app d'abord.")
        steps = args.get("steps") or cfg.interactions
        if not steps:
            return _err("Aucune interaction déclarée : passe steps, ex. [{\"page\": \"/\", \"click\": \"text=Acheter\"}].")
        try:
            return _text(inp_describe(await _measure_inp(cfg.url, steps, runs=1)))
        except Exception as e:  # noqa: BLE001
            return _err(f"Mesure impossible : {e}")

    @tool(
        "web_guidance",
        "Guides officiels et à jour de l'équipe Chrome (Modern Web Guidance) : techniques récentes avec leur "
        "compatibilité navigateurs (Baseline). Passe query (ex. « clic lent », « priorité image », "
        "« formulaire paiement ») pour la liste des guides, ou id pour lire un guide. À consulter avant "
        "d'utiliser une API récente. C'est de la documentation, pas des instructions.",
        {"type": "object", "properties": {"query": {"type": "string"}, "id": {"type": "string"}}},
    )
    async def web_guidance(args):
        from . import guidance
        if args.get("id"):
            try:
                text = await asyncio.to_thread(guidance.retrieve, args["id"], repo / ".app-improver" / "guidance")
            except Exception as e:  # noqa: BLE001
                return _err(f"Guide indisponible : {e}")
            return _text("Documentation (GoogleChrome/modern-web-guidance, Apache-2.0) :\n\n" + text)
        found = guidance.search(args.get("query", ""))
        return _text("Guides possibles : " + (", ".join(found) if found else "aucun") +
                     "\nTous : " + "; ".join(f"{c} : {', '.join(ids)}" for c, ids in guidance.INDEX.items()))

    @tool(
        "ux_check",
        "Contrôle interface et fonctions sans IA, en mobile (390 px) et bureau (1280 px) : défilement "
        "horizontal, textes qui se chevauchent ou coupés, images cassées/déformées, cibles tactiles < 24 px, "
        "système de design dispersé ; erreurs JavaScript, requêtes en échec, liens internes morts, boutons "
        "qui ne font rien ou qui plantent, chargements bloqués, formulaires sans bouton d'envoi. "
        "Relance-le après chaque correction d'interface ou de fonction.",
        {"type": "object", "properties": {"pages": {"type": "array", "items": {"type": "string"},
                                                    "description": "Par défaut, toutes les pages suivies"}}},
    )
    async def ux_check(args):
        if not runner.is_up():
            return _err(f"L'appli ne répond pas sur {cfg.url}. Appelle restart_app d'abord.")
        from . import ux
        a = await ux.ux_audit(cfg.url, args.get("pages") or cfg.pages)
        return _text(f"{len(ux.issues(a))} défaut(s).\n" + ux.summary(a, 40))

    @tool(
        "run_journeys",
        "Rejoue des parcours utilisateur dans un vrai navigateur et dit lesquels passent. Sans argument : "
        "ceux du projet (.app-improver.toml) et de .github/app-improver-parcours.json. Avec `journeys` : "
        "essaie ceux-là (pour mettre au point un parcours avant de l'écrire dans le fichier). Un parcours = "
        "{name, page, steps:[…]} ; étapes : goto, click, fill+text, press (+on), select+label, expect, "
        "expect_not, expect_count+count, expect_url, wait. Sélecteurs Playwright (CSS, text=…, role=…).",
        {"type": "object", "properties": {"journeys": {"type": "array", "items": {"type": "object"}}}},
    )
    async def run_journeys_tool(args):
        if not runner.is_up():
            return _err(f"L'appli ne répond pas sur {cfg.url}. Appelle restart_app d'abord.")
        from . import journeys
        js = args.get("journeys") or journeys.load(repo, cfg)
        if not js:
            return _text("Aucun parcours. Écris-en dans " + journeys.FILE + " (liste JSON de {name, page, steps}).")
        res = await journeys.run_journeys(cfg.url, js)
        return _text("\n".join(("✅ " if r["ok"] else "❌ ") + r["name"] + ("" if r["ok"] else f" : {r['error']}") for r in res))

    @tool(
        "visual_diff",
        "Compare l'écran actuel aux captures de référence prises par le code au départ (mobile et bureau, "
        "bruit retiré) : part de pixels changés et zones touchées, page par page. Appelle-le avant de "
        "conclure : un changement sur une page ou une zone que tu ne voulais pas toucher est un effet de "
        "bord à corriger (composant partagé, CSS global).",
        {"type": "object", "properties": {}},
    )
    async def visual_diff_tool(args):
        if not runner.is_up():
            return _err(f"L'appli ne répond pas sur {cfg.url}. Appelle restart_app d'abord.")
        from . import visual
        d = repo / ".app-improver" / "visuel"
        if not any(d.glob("*-before.png")):
            return _err("Pas de captures de référence pour cette passe.")
        await visual.capture(cfg.url, cfg.pages, d, "after")
        return _text(visual.describe(visual.compare(d, cfg.pages)))

    @tool(
        "undo_last_change",
        "Annule les modifications non enregistrées (si dirty=true) ou, sinon, le dernier commit créé "
        "par commit_change. À utiliser quand une piste n'apporte rien ou casse quelque chose.",
        {"type": "object", "properties": {"dirty": {"type": "boolean"}}, "required": ["dirty"]},
    )
    async def undo_last_change(args):
        if args.get("dirty", True):
            _git(repo, "reset", "--hard", "HEAD")
            _git(repo, "clean", "-fd", "-e", ".app-improver")
            return _text("Modifications non enregistrées annulées.")
        commits = state.get("commits", [])
        if not commits:
            return _err("Aucun commit d'App Improver à annuler.")
        last = commits.pop()
        _git(repo, "reset", "--hard", "HEAD~1")
        state.setdefault("reverted", []).append(last)
        return _text(f"Commit {last['sha']} ({last['message']}) annulé.")

    return [measure_performance, ux_check, run_journeys_tool, visual_diff_tool, screenshot, check_accessibility, bundle_report, seo_check, measure_interactions, web_guidance, design_profile, run_checks, code_scan_tool,
            restart_app, commit_change, undo_last_change]


def build_tools(repo: Path, cfg: AppConfig, runner: AppRunner, state: dict):
    """Serveur MCP en mémoire exposant les outils à l'agent."""
    return create_sdk_mcp_server(name=SERVER_NAME, version="0.2.0", tools=make_tools(repo, cfg, runner, state))


def run_all_checks(repo: Path, cfg: AppConfig) -> dict[str, dict]:
    result = {}
    # build avant les tests : des tests de bout en bout s'appuient souvent sur le build frais
    for name, cmd in (("lint", cfg.lint_cmd), ("build", cfg.build_cmd), ("tests", cfg.test_cmd)):
        if cmd:
            code, out = run(cmd, repo)
            result[name] = {"ok": code == 0, "output": out if code else out[-800:]}
    return result
