"""Parcours utilisateur rejoués à chaque passe : des tests de bout en bout qui vivent dans le dépôt.

Les outils de QA du marché (QA Wolf, Playwright Test Agents, Shiplight…) écrivent des tests qui restent
dans le projet et repassent à chaque PR. App Improver fait de même, sans framework de test à installer :

* le projet décrit ses parcours dans `.app-improver.toml` (`journeys = [...]`) ;
* l'agent en ajoute quand il répare une fonction ou en construit une, dans
  `.github/app-improver-parcours.json` (relu dans la PR, comme la mémoire) ;
* tous sont rejoués avant/après : un parcours qui marchait et qui casse bloque la PR, un parcours
  ajouté par l'agent doit passer.

Étapes possibles (une clé d'action par étape) :
  {"goto": "/page"}                     {"click": "text=Ajouter"}   {"fill": "#nom", "text": "…"}
  {"press": "Enter"} (ou {"press": "Enter", "on": "#nom"})        {"select": "#qui", "label": "Inès"}
  {"expect": "text=Tâche ajoutée"}  (visible)      {"expect_not": ".erreur"}
  {"expect_count": "#liste li", "count": 4}       {"expect_url": "qui=In"}       {"wait": 300}
Les sélecteurs sont ceux de Playwright (CSS, text=, role=button[name="…"]).
"""
from __future__ import annotations

import json
from pathlib import Path

from . import auth

FILE = ".github/app-improver-parcours.json"


def load(repo: Path, cfg) -> list[dict]:
    out = [dict(j, source="config") for j in (getattr(cfg, "journeys", None) or [])]
    f = repo / FILE
    if f.exists():
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            out += [dict(j, source="agent") for j in (data if isinstance(data, list) else data.get("journeys", []))]
        except (json.JSONDecodeError, AttributeError) as e:
            out.append({"name": f"{FILE} illisible", "steps": [], "source": "agent", "invalid": str(e)[:120]})
    return out


def _url(base: str, page: str) -> str:
    return base.rstrip("/") + (page if page.startswith("/") else "/" + page)


async def _run_one(ctx, base: str, j: dict) -> dict:
    from playwright.async_api import expect
    if j.get("invalid"):
        return {"name": j["name"], "ok": False, "error": j["invalid"], "step": 0}
    pg = await ctx.new_page()
    errors: list[str] = []
    pg.on("pageerror", lambda e: errors.append(str(e).splitlines()[0][:120]))
    pg.on("dialog", lambda d: __import__("asyncio").ensure_future(d.accept()))
    steps = j.get("steps") or []
    try:
        if not steps or "goto" not in steps[0]:
            await pg.goto(_url(base, j.get("page", "/")), wait_until="networkidle", timeout=30_000)
        errors.clear()  # une erreur au chargement relève de ux_check ; ici comptent celles des actions
        for n, s in enumerate(steps, 1):
            try:
                if "goto" in s:
                    await pg.goto(_url(base, s["goto"]), wait_until="networkidle", timeout=30_000)
                    errors.clear()
                elif "click" in s:
                    await pg.locator(s["click"]).first.click(timeout=5_000)
                    await pg.wait_for_timeout(150)
                elif "fill" in s:
                    await pg.locator(s["fill"]).first.fill(str(s.get("text", "")), timeout=5_000)
                elif "press" in s:
                    if s.get("on"):
                        await pg.locator(s["on"]).first.press(s["press"], timeout=5_000)
                    else:
                        await pg.keyboard.press(s["press"])
                    await pg.wait_for_timeout(150)
                elif "select" in s:
                    await pg.locator(s["select"]).first.select_option(label=s.get("label"), timeout=5_000)
                elif "expect" in s:
                    await expect(pg.locator(s["expect"]).first).to_be_visible(timeout=5_000)
                elif "expect_not" in s:
                    await expect(pg.locator(s["expect_not"])).to_have_count(0, timeout=5_000)
                elif "expect_count" in s:
                    await expect(pg.locator(s["expect_count"])).to_have_count(int(s["count"]), timeout=5_000)
                elif "expect_url" in s:
                    await pg.wait_for_function("(t) => decodeURIComponent(location.href).includes(t)",
                                               arg=s["expect_url"], timeout=5_000)
                elif "wait" in s:
                    await pg.wait_for_timeout(min(int(s["wait"]), 5_000))
                else:
                    return {"name": j.get("name", "?"), "ok": False, "step": n, "error": f"étape inconnue : {s}"}
            except Exception as e:  # noqa: BLE001
                msg = str(e).splitlines()[0][:160]
                return {"name": j.get("name", "?"), "ok": False, "step": n,
                        "error": f"étape {n} {json.dumps(s, ensure_ascii=False)[:120]} : {msg}"
                                 + (f" (erreur JS : {errors[-1]})" if errors else "")}
        if errors:
            return {"name": j.get("name", "?"), "ok": False, "step": len(steps), "error": f"erreur JavaScript : {errors[0]}"}
        return {"name": j.get("name", "?"), "ok": True}
    finally:
        await pg.close()


async def run_journeys(base: str, journeys: list[dict]) -> list[dict]:
    if not journeys:
        return []
    from playwright.async_api import async_playwright
    from .tools import _launch
    out = []
    async with async_playwright() as p:
        browser = await _launch(p)
        try:
            for j in journeys:
                # contexte neuf par parcours : pas d'état (localStorage, panier) qui fuit de l'un à l'autre
                ctx = await browser.new_context(viewport={"width": 1280, "height": 900}, **auth.context_options())
                r = await _run_one(ctx, base, j)
                r["source"] = j.get("source", "")
                out.append(r)
                await ctx.close()
        finally:
            await browser.close()
    return out


def gate(before: list[dict] | None, after: list[dict] | None) -> list[str]:
    """Un parcours qui marchait et qui casse, ou un parcours ajouté par l'agent qui ne passe pas."""
    if after is None:
        return []
    was_ok = {r["name"] for r in (before or []) if r["ok"]}
    known = {r["name"] for r in (before or [])}
    regs = []
    for r in after:
        if r["ok"]:
            continue
        if r["name"] in was_ok:
            regs.append(f"parcours cassé : « {r['name']} » ({r['error']})")
        elif r["name"] not in known:
            regs.append(f"parcours ajouté qui ne passe pas : « {r['name']} » ({r['error']})")
    return regs


def describe(results: list[dict] | None) -> str:
    if not results:
        return ("Aucun parcours rejouable pour l'instant. Quand tu répares ou construis une fonction, ajoute son "
                f"parcours dans {FILE} (voir l'outil run_journeys) : il sera rejoué à chaque PR.")
    ok = sum(r["ok"] for r in results)
    lines = [f"Parcours rejoués au départ : {ok}/{len(results)} passent."]
    lines += [f"- ❌ {r['name']} : {r['error']}" for r in results if not r["ok"]][:10]
    lines.append(f"Les parcours qui passent doivent continuer de passer. Ceux qui échouent révèlent souvent une "
                 f"fonction cassée à réparer. Ajoute le parcours de toute fonction réparée ou construite dans {FILE}.")
    return "\n".join(lines)


def render_table(before: list[dict] | None, after: list[dict] | None) -> str:
    if not before and not after:
        return ""
    b = {r["name"]: r for r in before or []}
    a = {r["name"]: r for r in after or []}
    rows = ["| Parcours | Avant | Après |", "|---|---|---|"]
    for name in list(b) + [n for n in a if n not in b]:
        st = lambda r: "–" if r is None else ("✅" if r["ok"] else "❌")  # noqa: E731
        rows.append(f"| {name}{' (nouveau)' if name not in b else ''} | {st(b.get(name))} | {st(a.get(name))} |")
    return "**Parcours utilisateur rejoués**\n\n" + "\n".join(rows) + "\n"


SPEC = "tests/app-improver.spec.ts"


def to_playwright(journeys: list[dict]) -> str:
    """Traduit les parcours en un vrai fichier de test Playwright (@playwright/test), lisible et modifiable :
    le projet garde ses tests même sans App Improver, et les lance dans sa propre CI."""
    q = lambda v: json.dumps(str(v), ensure_ascii=False)  # noqa: E731
    out = ["// Généré par App Improver à partir de .github/app-improver-parcours.json.",
           "// À lancer avec : npx playwright test (baseURL dans playwright.config, ex. http://localhost:3000).",
           "import { test, expect } from '@playwright/test';", ""]
    for j in journeys:
        if j.get("invalid"):
            continue
        steps = j.get("steps") or []
        out.append(f"test({q(j.get('name', 'parcours'))}, async ({{ page }}) => {{")
        out.append("  const errors: string[] = [];")
        out.append("  page.on('pageerror', (e) => errors.push(e.message));")
        if not steps or "goto" not in steps[0]:
            out.append(f"  await page.goto({q(j.get('page', '/'))}, {{ waitUntil: 'networkidle' }});")
            out.append("  errors.length = 0; // une erreur au chargement relève d'un autre contrôle ; ici comptent les actions")
        for s in steps:
            if "goto" in s:
                line = f"await page.goto({q(s['goto'])}, {{ waitUntil: 'networkidle' }});\n  errors.length = 0;"
            elif "click" in s:
                line = f"await page.locator({q(s['click'])}).first().click();"
            elif "fill" in s:
                line = f"await page.locator({q(s['fill'])}).first().fill({q(s.get('text', ''))});"
            elif "press" in s:
                line = (f"await page.locator({q(s['on'])}).first().press({q(s['press'])});" if s.get("on")
                        else f"await page.keyboard.press({q(s['press'])});")
            elif "select" in s:
                line = f"await page.locator({q(s['select'])}).first().selectOption({{ label: {q(s.get('label', ''))} }});"
            elif "expect" in s:
                line = f"await expect(page.locator({q(s['expect'])}).first()).toBeVisible();"
            elif "expect_not" in s:
                line = f"await expect(page.locator({q(s['expect_not'])})).toHaveCount(0);"
            elif "expect_count" in s:
                line = f"await expect(page.locator({q(s['expect_count'])})).toHaveCount({int(s['count'])});"
            elif "expect_url" in s:
                line = f"await expect.poll(() => decodeURIComponent(page.url())).toContain({q(s['expect_url'])});"
            elif "wait" in s:
                line = f"await page.waitForTimeout({min(int(s['wait']), 5000)});"
            else:
                line = f"// étape non traduite : {json.dumps(s, ensure_ascii=False)}"
            out.append("  " + line)
        out.append("  expect(errors, 'erreurs JavaScript pendant le parcours').toEqual([]);")
        out += ["});", ""]
    return "\n".join(out)


def has_playwright_test(repo: Path) -> bool:
    try:
        pkg = json.loads((repo / "package.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return False
    return "@playwright/test" in {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}


def export(repo: Path, cfg) -> Path | None:
    """Écrit tests/app-improver.spec.ts si le projet utilise déjà @playwright/test (sinon rien : pas de
    dépendance imposée)."""
    js = [j for j in load(repo, cfg) if not j.get("invalid")]
    if not js or not has_playwright_test(repo):
        return None
    p = repo / SPEC
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(to_playwright(js), encoding="utf-8")
    return p
