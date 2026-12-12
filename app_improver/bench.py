"""Banc d'essai : fait tourner App Improver sur des applis de test, avec plusieurs modèles, et compare.

Chaque essai part d'une copie neuve de l'appli de test (dépôt git temporaire), lance `improve` sans
ouvrir de PR, puis relève ce que la contre-mesure indépendante a constaté.
"""
from __future__ import annotations

import asyncio
import json
import shutil
import statistics
import subprocess
import tempfile
import time
import tomllib
from pathlib import Path

from .agent import run_agent
from .app_runner import run
from .config import AppConfig

MODELS = {
    "opus": "claude-opus-5-5",
    "sonnet": "claude-sonnet-5-5",
    "haiku": "claude-haiku-5-5",
}
APPS_DIR = Path(__file__).resolve().parent / "bench_apps"


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


def prepare_copy(app: Path, dest: Path) -> Path:
    shutil.copytree(app, dest, ignore=shutil.ignore_patterns("node_modules", "dist", ".app-improver"))
    cfg = AppConfig.load(dest)
    if cfg.install_cmd:
        run(cfg.install_cmd, dest)
    _git(dest, "init", "-q", "-b", "main")
    _git(dest, "-c", "user.name=bench", "-c", "user.email=bench@example.com", "add", "-A")
    _git(dest, "-c", "user.name=bench", "-c", "user.email=bench@example.com", "commit", "-qm", "appli de test")
    _git(dest, "config", "user.name", "app-improver-bench")
    _git(dest, "config", "user.email", "bench@example.com")
    return dest


def _avg(pages: dict, key: str) -> float | None:
    vals = [m["scores"].get(key) for m in pages.values() if m.get("scores", {}).get(key) is not None]
    return round(statistics.mean(vals), 1) if vals else None


def summarize(app: str, model: str, effort: str, res, error: str = "") -> dict:
    if error:
        return {"app": app, "model": model, "effort": effort, "error": error}
    b, f = res.baseline, res.final or res.baseline
    row = {"app": app, "model": model, "effort": effort,
           "cost_usd": round(res.cost_usd or 0, 3), "duration_s": res.duration_s,
           "commits": len(res.commits), "reverted": len(res.reverted),
           "regressions": len(res.regressions), "checks_ok": all(res.checks.values()) if res.checks else None,
           "findings": len(res.report.get("findings", []))}
    for k in ("performance", "accessibility", "best-practices", "seo"):
        before, after = _avg(b, k), _avg(f, k)
        row[f"{k}_before"], row[f"{k}_after"] = before, after
        row[f"{k}_gain"] = round(after - before, 1) if before is not None and after is not None else None
    if res.bundle_before and res.bundle_after:
        row["js_kb_before"], row["js_kb_after"] = res.bundle_before["js_kb"], res.bundle_after["js_kb"]
    if res.seo_before:
        def imp(a):
            return a["counts"]["haute"] + a["counts"]["moyenne"]
        row["seo_issues_before"] = imp(res.seo_before)
        row["seo_issues_after"] = imp(res.seo_after or res.seo_before)
    if res.inp_before:
        row["inp_before"] = res.inp_before["inp_ms"]
        row["inp_after"] = (res.inp_after or res.inp_before)["inp_ms"]
    gains = [row.get(f"{k}_gain") or 0 for k in ("performance", "accessibility", "best-practices", "seo")]
    # Score global : gain moyen, pénalisé par les régressions et les tests cassés.
    inp_bonus = 0.0
    if row.get("inp_before") and row.get("inp_after") is not None and row["inp_before"] > 200:
        inp_bonus = max(-30.0, min(30.0, (row["inp_before"] - row["inp_after"]) / 10))
    row["score"] = round(sum(gains) / 4 + inp_bonus - 10 * row["regressions"] - (25 if row["checks_ok"] is False else 0), 1)
    return row


def bench_task(app: str) -> tuple[str, dict]:
    """« vitrine » = amélioration ; « vitrine@build » = création d'écran décrite dans [bench] du toml."""
    name, _, mode = app.partition("@")
    data = tomllib.loads((APPS_DIR / name / ".app-improver.toml").read_text(encoding="utf-8"))
    spec = data.get("bench", {})
    mode = mode or "improve"
    return name, {"mode": mode, "description": spec.get(f"{mode}_description", ""),
                  "check": spec.get(f"{mode}_check", ""), "setup": spec.get(f"{mode}_setup", "")}


async def run_bench(models: list[str], apps: list[str], effort: str, out: Path, repeat: int = 1) -> list[dict]:
    out.mkdir(parents=True, exist_ok=True)
    results: list[dict] = []
    for app in apps:
        for model in models:
            for n in range(repeat):
                label = f"{app} × {model}" + (f" #{n + 1}" if repeat > 1 else "")
                print(f"\n=== {label} ===")
                tmp = Path(tempfile.mkdtemp(prefix="app-improver-bench-"))
                try:
                    name, task = bench_task(app)
                    repo = prepare_copy(APPS_DIR / name, tmp / name)
                    if task.get("setup"):
                        # Prépare l'état de départ : la « PR » à relire, ou un historique (commits passés).
                        run(task["setup"], repo)
                        _git(repo, "-c", "user.name=bench", "-c", "user.email=bench@example.com", "add", "-A")
                        if subprocess.run(["git", "status", "--porcelain"], cwd=repo, capture_output=True, text=True).stdout.strip():
                            _git(repo, "-c", "user.name=bench", "-c", "user.email=bench@example.com", "commit", "-qm", "PR à relire")
                    res = await run_agent(repo, task["mode"], description=task["description"],
                                          open_pr=False, verbose=False,
                                          overrides={"model": MODELS.get(model, model), "effort": effort,
                                                     "escalate_model": ""})  # comparaison pure
                    row = summarize(app, model, effort, res)
                    if task["check"]:
                        # Critères d'acceptation de l'écran demandé, vérifiés par un script de l'appli de test.
                        code, out_chk = run(task["check"], repo)
                        row["task_ok"] = code == 0
                        print(f"  CRITÈRES {'OK' if code == 0 else 'ÉCHEC'} : {out_chk.strip()[-400:]}")
                        row["score"] = round(row["score"] + (30 if code == 0 else -30), 1)
                    shutil.copytree(repo / ".app-improver", out / f"{app}-{model}-{n + 1}", dirs_exist_ok=True)
                    diff = subprocess.run(["git", "diff", "main", "--stat"], cwd=repo, capture_output=True, text=True).stdout
                    (out / f"{app}-{model}-{n + 1}" / "diff-stat.txt").write_text(diff, encoding="utf-8")
                    patch = subprocess.run(["git", "diff", "main"], cwd=repo, capture_output=True, text=True).stdout
                    (out / f"{app}-{model}-{n + 1}" / "changes.patch").write_text(patch, encoding="utf-8")
                    # Aussi dans le journal du run : lisible même sans télécharger l'artefact.
                    print(f"--- commits {label} ---")
                    for c in res.commits:
                        print(f"  {c['sha']} {c['message']} | {c['impact']}")
                    for x in res.regressions:
                        print(f"  RÉGRESSION {x}")
                    for b_, a_ in zip((res.inp_before or {}).get("steps", []), (res.inp_after or res.inp_before or {}).get("steps", [])):
                        print(f"  INP {b_['step']} : {b_['ms']} → {a_['ms']} ms {a_.get('error') or ''}")
                    if res.slow_before:
                        print(f"  3G LENTE {res.slow_before['page']} : LCP {res.slow_before['LCP_s']} → "
                              f"{(res.slow_after or {}).get('LCP_s', '–')} s, FCP {res.slow_before['FCP_s']} → "
                              f"{(res.slow_after or {}).get('FCP_s', '–')} s")
                    if res.security_before:
                        nb, na = res.security_before.get("npm"), (res.security_after or {}).get("npm")
                        print(f"  SÉCURITÉ npm {nb and {k: nb[k] for k in ('critical', 'high', 'moderate')}} → "
                              f"{na and {k: na[k] for k in ('critical', 'high', 'moderate')}} ; en-têtes manquants "
                              f"{len(res.security_before.get('headers', []))} → {len((res.security_after or {}).get('headers', []))}")
                    if res.ux_before:
                        from .ux import counts as ux_counts
                        print(f"  INTERFACE/FONCTIONS {sum(ux_counts(res.ux_before).values())} → "
                              f"{sum(ux_counts(res.ux_after).values()) if res.ux_after else '–'} : {ux_counts(res.ux_after or res.ux_before)}")
                    if res.journeys_before or res.journeys_after:
                        jb, ja = res.journeys_before or [], res.journeys_after or []
                        print(f"  PARCOURS {sum(r['ok'] for r in jb)}/{len(jb)} → {sum(r['ok'] for r in ja)}/{len(ja)} : "
                              + "; ".join(f"{r['name']} {'OK' if r['ok'] else 'ÉCHEC ' + r['error'][:120]}" for r in ja))
                    if res.factcheck:
                        fc = res.factcheck
                        print(f"  FAITS {len(fc['claims_ok'])}/{len(fc['claims_ok']) + len(fc['claims_bad'])} chiffres confirmés, "
                              f"{len(fc['refs_bad'])} référence(s) fausse(s) : " + "; ".join((fc["claims_bad"] + fc["refs_bad"])[:4]))
                    if res.visual_diff:
                        print("  VISUEL " + "; ".join(f"{k} {v['share'] * 100:.1f} % ({len(v['zones'])} zone(s))"
                                                      for k, v in res.visual_diff.items()))
                    bilan = repo / ".app-improver" / "bilan.html"
                    if bilan.exists():
                        print(f"  BILAN client : {len(bilan.read_text(encoding='utf-8'))} caractères")
                    if res.seo_after or res.seo_before:
                        from .seo import all_issues
                        left = [(p, i) for p, i in all_issues(res.seo_after or res.seo_before) if i["severity"] != "basse"]
                        for p, i in left:
                            print(f"  SEO RESTANT [{i['severity']}] {p} {i['code']} : {i['detail']}")
                    print(diff)
                except Exception as e:  # noqa: BLE001
                    row = summarize(app, model, effort, None, error=str(e)[:300])
                finally:
                    shutil.rmtree(tmp, ignore_errors=True)
                print(json.dumps(row, ensure_ascii=False))
                results.append(row)
                (out / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "results.md").write_text(render(results), encoding="utf-8")
    return results


def render(results: list[dict]) -> str:
    lines = ["# Banc d'essai App Improver\n",
             "| Appli | Modèle | Perf | Accessibilité | Bonnes pratiques | SEO | Problèmes SEO | INP (ms) | Commits | Annulés | Régressions | Tests | Coût | Durée | Score |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in results:
        if r.get("error"):
            lines.append(f"| {r['app']} | {r['model']} | erreur : {r['error'][:80]} |||||||||||")
            continue

        def g(k):
            return f"{r.get(k + '_before')} → {r.get(k + '_after')}"
        lines.append(f"| {r['app']} | {r['model']} | {g('performance')} | {g('accessibility')} | {g('best-practices')} | "
                     f"{g('seo')} | {g('seo_issues')} | {g('inp') if 'inp_before' in r else '–'} | {r['commits']} | {r['reverted']} | {r['regressions']} | "
                     f"{'✅' if r['checks_ok'] else '❌' if r['checks_ok'] is False else '–'} | "
                     f"{r['cost_usd']:.2f} $ | {r['duration_s']:.0f} s | **{r['score']}** |")
    by_model: dict[str, list[dict]] = {}
    for r in results:
        if not r.get("error"):
            by_model.setdefault(r["model"], []).append(r)
    if by_model:
        lines += ["\n## Par modèle (moyenne sur les applis)\n",
                  "| Modèle | Score moyen | Gain perf | Gain accessibilité | Régressions | Tests cassés | Coût moyen | Score par dollar |",
                  "|---|---|---|---|---|---|---|---|"]
        for m, rows in by_model.items():
            sc = statistics.mean(r["score"] for r in rows)
            cost = statistics.mean(r["cost_usd"] for r in rows)
            lines.append(
                f"| {m} | {sc:.1f} | {statistics.mean(r['performance_gain'] or 0 for r in rows):+.1f} | "
                f"{statistics.mean(r['accessibility_gain'] or 0 for r in rows):+.1f} | "
                f"{sum(r['regressions'] for r in rows)} | {sum(1 for r in rows if r['checks_ok'] is False)} | "
                f"{cost:.2f} $ | {sc / cost if cost else 0:.1f} |")
    return "\n".join(lines) + "\n"


def list_apps() -> list[str]:
    apps = []
    for p in sorted(APPS_DIR.iterdir()):
        if (p / ".app-improver.toml").exists():
            apps.append(p.name)
            spec = tomllib.loads((p / ".app-improver.toml").read_text(encoding="utf-8")).get("bench", {})
            apps += [f"{p.name}@{k.removesuffix('_description')}" for k in spec if k.endswith("_description")]
    return apps
