"""Mode garde : compare la branche d'une PR (même écrite par un humain) à sa base, sans IA.

Idée reprise de Lighthouse CI (assertions, médiane de N passes, statut bloquant) et de
size-limit (poids du bundle), réunis dans un seul commentaire de PR. Gratuit : aucun appel au modèle.
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from . import github
from .agent import _seo, confirmed_regressions, measure_pages, resolve_pages
from .app_runner import AppRunner, run
from .config import AppConfig
from .measure import bundle_gate, bundle_stats
from .seo import render_table as seo_table, seo_gate


async def measure_tree(tree: Path, cfg: AppConfig, out: Path, baseline: dict | None = None):
    if cfg.install_cmd:
        run(cfg.install_cmd, tree)
    runner = AppRunner(tree, cfg)
    try:
        msg = runner.start()
        print(f"[garde] {tree.name} : {msg}")
        resolve_pages(cfg, runner)
        pages = await measure_pages(cfg, runner, out)
        confirmed = await confirmed_regressions(cfg, runner, baseline, pages, out) if baseline is not None else []
        pages_seo = await _seo(cfg, runner)
    finally:
        runner.stop()
    bundle = bundle_stats(tree / cfg.dist_dir) if cfg.dist_dir else None
    return (pages, bundle, confirmed, pages_seo) if baseline is not None else (pages, bundle, pages_seo)


async def run_guard(repo: Path, base: str | None, pr_number: int | None) -> int:
    repo = repo.resolve()
    cfg = AppConfig.load(repo)
    base = base or f"origin/{cfg.base_branch}"
    out = repo / ".app-improver"
    out.mkdir(exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="app-improver-base-"))
    try:
        subprocess.run(["git", "worktree", "add", "--detach", str(tmp / "base"), base],
                       cwd=repo, check=True, capture_output=True)
        before, b_before, seo_b = await measure_tree(tmp / "base", cfg, out / "lighthouse-base")
        after, b_after, confirmed, seo_a = await measure_tree(repo, cfg, out / "lighthouse", baseline=before)
    finally:
        subprocess.run(["git", "worktree", "remove", "--force", str(tmp / "base")], cwd=repo, capture_output=True)
        shutil.rmtree(tmp, ignore_errors=True)

    problems: list[str] = []
    lines = [f"## App Improver · contrôle de performance\n\nBase `{base}` → cette branche, mobile, "
             f"médiane de {cfg.lighthouse_runs} passe(s).\n",
             "| Page | Perf | Accessibilité | Bonnes pratiques | SEO | LCP | TBT | CLS |\n|---|---|---|---|---|---|---|---|"]
    problems += confirmed
    for page, b in before.items():
        a = after.get(page, {})

        def c(key, sub):
            return f"{b.get(sub, {}).get(key, '–')} → {a.get(sub, {}).get(key, '–')}"

        lines.append(f"| `{page}` | {c('performance', 'scores')} | {c('accessibility', 'scores')} | "
                     f"{c('best-practices', 'scores')} | {c('seo', 'scores')} | {c('LCP', 'metrics')} | "
                     f"{c('TBT', 'metrics')} | {c('CLS', 'metrics')} |")
    if b_before and b_after:
        lines.append(f"\n**Poids du build (gzip)** : JS {b_before['js_kb']} → {b_after['js_kb']} Ko, "
                     f"CSS {b_before['css_kb']} → {b_after['css_kb']} Ko")
        problems += bundle_gate(b_before, b_after, cfg.budgets)
    if seo_b:
        lines.append("\n" + seo_table(seo_b, seo_a))
        problems += seo_gate(seo_b, seo_a)
    lines.append("\n### " + ("⚠️ Régressions\n\n" + "\n".join(f"- {p}" for p in problems)
                             if problems else "✅ Aucune régression au-delà du bruit"))
    body = "\n".join(lines)
    (out / "report-guard.md").write_text(body, encoding="utf-8")
    print(body)
    if pr_number:
        github.comment_pr(repo, pr_number, out / "report-guard.md")
    return 1 if problems else 0
