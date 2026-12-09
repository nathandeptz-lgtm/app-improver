"""Réactivité aux clics et à la saisie (INP), que Lighthouse ne mesure pas.

Lighthouse charge la page sans jamais cliquer : un bouton qui gèle l'écran 450 ms ou une recherche qui
reconstruit 3 000 fiches à chaque touche passent inaperçus (constaté au banc : l'agent le signalait
lui-même, « mesuré par lecture du code »). Ici, on rejoue les interactions déclarées dans
`interactions` avec un processeur ralenti comme sur mobile, et on relève la durée des événements
(PerformanceEventTiming, la même source que l'INP de Chrome).

Format dans .app-improver.toml, section [app] :
    interactions = [
      { page = "/article.html", click = "text=Lire plus" },
      { page = "/", type = "[placeholder*=Rechercher]", text = "lampe" },
    ]
Les sélecteurs suivent la syntaxe Playwright (CSS, text=..., >> nth=0).
"""
from __future__ import annotations

import statistics

OBSERVER_JS = """
window.__evt = []; window.__loaf = [];
new PerformanceObserver(list => {
  for (const e of list.getEntries()) window.__evt.push({name: e.name, duration: e.duration, id: e.interactionId || 0,
    start: e.startTime, pstart: e.processingStart, pend: e.processingEnd});
}).observe({type: 'event', buffered: true, durationThreshold: 16});
// Long Animation Frames (Chrome 123+) : quels scripts ont occupé l'image où l'interaction attendait.
try {
  new PerformanceObserver(list => {
    for (const f of list.getEntries()) window.__loaf.push({start: f.startTime, end: f.startTime + f.duration,
      render: f.renderStart ? Math.round(f.startTime + f.duration - f.renderStart) : 0,
      scripts: (f.scripts || []).map(x => ({src: (x.sourceURL || '').split('/').pop().split('?')[0],
        fn: x.sourceFunctionName || '', invoker: x.invoker || '', ms: Math.round(x.duration),
        layout: Math.round(x.forcedStyleAndLayoutDuration || 0)}))});
  }).observe({type: 'long-animation-frame', buffered: true});
} catch (e) {}
"""


def _label(step: dict) -> str:
    if "click" in step:
        return f"clic {step['click']} sur {step.get('page', '/')}"
    return f"saisie « {step.get('text', '')} » dans {step.get('type')} sur {step.get('page', '/')}"


async def _one_run(base_url: str, steps: list[dict], cpu_slowdown: int) -> list[dict]:
    from playwright.async_api import async_playwright

    out = []
    async with async_playwright() as pw:
        try:
            browser = await pw.chromium.launch()
        except Exception:  # noqa: BLE001
            browser = await pw.chromium.launch(channel="chrome")
        try:
            from . import auth
            ctx = await browser.new_context(viewport={"width": 412, "height": 900}, has_touch=True,
                                            **auth.context_options())
            await ctx.add_init_script(OBSERVER_JS)
            for step in steps:
                page = await ctx.new_page()
                cdp = await ctx.new_cdp_session(page)
                await cdp.send("Emulation.setCPUThrottlingRate", {"rate": cpu_slowdown})
                res = {"step": _label(step), "ms": None, "error": None}
                try:
                    await page.goto(base_url.rstrip("/") + "/" + step.get("page", "/").lstrip("/"),
                                    wait_until="networkidle", timeout=60_000)
                    await page.wait_for_timeout(500)
                    await page.evaluate("window.__evt = []")
                    if "click" in step:
                        await page.locator(step["click"]).first.click(timeout=10_000)
                    else:
                        loc = page.locator(step["type"]).first
                        await loc.click(timeout=10_000)
                        await page.evaluate("window.__evt = []")  # on mesure la frappe, pas le clic de focus
                        await loc.press_sequentially(step.get("text", ""), delay=120)
                    await page.wait_for_timeout(800)
                    evts = await page.evaluate("window.__evt")
                    # Une interaction = le plus long événement d'un même interactionId ; on garde la pire.
                    by_id: dict = {}
                    for e in evts:
                        if e["id"]:
                            by_id[e["id"]] = max(by_id.get(e["id"], 0), e["duration"])
                    res["ms"] = round(max(by_id.values())) if by_id else 16
                    if by_id:
                        res["diag"] = _diagnose(evts, await page.evaluate("window.__loaf"), max(by_id, key=by_id.get))
                except Exception as e:  # noqa: BLE001
                    res["error"] = str(e).splitlines()[0][:160]
                finally:
                    await page.close()
                out.append(res)
        finally:
            await browser.close()
    return out


def _diagnose(evts: list[dict], loafs: list[dict], worst_id: int) -> dict:
    """Découpe la pire interaction comme Chrome (attente, traitement, affichage) et nomme les scripts en cause."""
    es = [e for e in evts if e["id"] == worst_id]
    start = min(e["start"] for e in es)
    end = max(e["start"] + e["duration"] for e in es)
    pstart = min(e["pstart"] for e in es)
    pend = max(e["pend"] for e in es)
    scripts: dict = {}
    for f in loafs:
        if f["end"] < start or f["start"] > end:
            continue
        for x in f["scripts"]:
            key = (x["src"] or "inline", x["fn"] or x["invoker"])
            cur = scripts.setdefault(key, {"script": key[0], "fonction": key[1], "ms": 0, "layout_force_ms": 0})
            cur["ms"] += x["ms"]
            cur["layout_force_ms"] += x["layout"]
    top = sorted(scripts.values(), key=lambda v: -v["ms"])[:4]
    return {"attente_ms": round(pstart - start), "traitement_ms": round(pend - pstart),
            "affichage_ms": round(end - pend), "scripts": [t for t in top if t["ms"] >= 5]}


def _advice(d: dict) -> str:
    parts = {"attente": d["attente_ms"], "traitement": d["traitement_ms"], "affichage": d["affichage_ms"]}
    worst = max(parts, key=parts.get)
    tip = {"attente": "le fil principal était déjà occupé (script au chargement, minuteur) : découpe ou diffère ce travail",
           "traitement": "le gestionnaire d'événement est trop long : fais le minimum, affiche, puis cède la main "
                         "(scheduler.yield / setTimeout) pour le reste ; évite les lectures de mise en page dans une boucle",
           "affichage": "le rendu qui suit est trop lourd : trop de DOM modifié d'un coup, styles/layout coûteux ; "
                        "limite ce qui change à l'écran (pagination, content-visibility, transform plutôt que layout)"}[worst]
    out = f"attente {d['attente_ms']} ms + traitement {d['traitement_ms']} ms + affichage {d['affichage_ms']} ms → surtout {worst} : {tip}"
    for t in d.get("scripts", []):
        out += f"\n    · {t['script']} {t['fonction']} : {t['ms']} ms" + (
            f" dont {t['layout_force_ms']} ms de mise en page forcée" if t["layout_force_ms"] >= 5 else "")
    return out


async def measure_interactions(base_url: str, steps: list[dict], runs: int = 3, cpu_slowdown: int = 4) -> dict | None:
    """{steps: [{step, ms, error}], inp_ms}. Médiane de `runs` passes par interaction."""
    if not steps:
        return None
    all_runs = [await _one_run(base_url, steps, cpu_slowdown) for _ in range(max(1, runs))]
    merged = []
    for i, step in enumerate(steps):
        vals = [r[i]["ms"] for r in all_runs if r[i]["ms"] is not None]
        errs = [r[i]["error"] for r in all_runs if r[i]["error"]]
        diags = [r[i]["diag"] for r in all_runs if r[i].get("diag")]
        merged.append({"step": _label(step), "ms": round(statistics.median(vals)) if vals else None,
                       "error": errs[0] if errs and not vals else None,
                       **({"diag": diags[len(diags) // 2]} if diags else {})})
    ok = [m["ms"] for m in merged if m["ms"] is not None]
    return {"steps": merged, "inp_ms": max(ok) if ok else None, "cpu_slowdown": cpu_slowdown}


def interactions_gate(before: dict | None, after: dict | None) -> list[str]:
    """Une interaction plus lente (+20 % et +50 ms) ou qui ne fonctionne plus bloque la PR."""
    if not before or not after:
        return []
    out = []
    for b, a in zip(before["steps"], after["steps"]):
        if b["ms"] is not None and a["ms"] is None:
            out.append(f"interaction devenue impossible : {b['step']} ({a.get('error') or 'élément introuvable'})")
        elif b["ms"] is not None and a["ms"] > b["ms"] * 1.2 and a["ms"] - b["ms"] > 50:
            out.append(f"interaction plus lente : {b['step']} {b['ms']} → {a['ms']} ms")
    return out


def describe(m: dict | None) -> str:
    if not m:
        return ""
    lines = [f"Réactivité (INP en labo, processeur ralenti ×{m['cpu_slowdown']}) : pire interaction "
             f"{m['inp_ms']} ms (bon : ≤ 200 ms)."]
    for s in m["steps"]:
        if s["ms"] is None:
            lines.append(f"- {s['step']} : échec ({s['error']})")
            continue
        lines.append(f"- {s['step']} : {s['ms']} ms")
        if s.get("diag") and s["ms"] > 200:
            lines.append("  " + _advice(s["diag"]))
    return "\n".join(lines)


def render_table(before: dict | None, after: dict | None) -> str:
    if not before:
        return ""
    after = after or before
    rows = "\n".join(f"| {b['step']} | {b['ms'] if b['ms'] is not None else 'échec'} | "
                     f"{a['ms'] if a['ms'] is not None else 'échec'} |"
                     for b, a in zip(before["steps"], after["steps"]))
    return ("**Réactivité aux interactions (INP en labo, ms, processeur ralenti ×"
            f"{before['cpu_slowdown']})**\n\n| Interaction | Avant | Après |\n|---|---|---|\n{rows}\n")
