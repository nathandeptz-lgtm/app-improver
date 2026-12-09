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
window.__evt = [];
new PerformanceObserver(list => {
  for (const e of list.getEntries()) window.__evt.push({name: e.name, duration: e.duration, id: e.interactionId || 0});
}).observe({type: 'event', buffered: true, durationThreshold: 16});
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
                except Exception as e:  # noqa: BLE001
                    res["error"] = str(e).splitlines()[0][:160]
                finally:
                    await page.close()
                out.append(res)
        finally:
            await browser.close()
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
        merged.append({"step": _label(step), "ms": round(statistics.median(vals)) if vals else None,
                       "error": errs[0] if errs and not vals else None})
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
    lines += [f"- {s['step']} : {s['ms']} ms" if s["ms"] is not None else f"- {s['step']} : échec ({s['error']})"
              for s in m["steps"]]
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
