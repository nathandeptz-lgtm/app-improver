"""Orchestration : mesure de référence, agent Claude, contre-mesure indépendante, puis PR.

Le code (pas l'agent) garde la main sur ce qui compte : branche, mesures de référence,
contrôle anti-régression, vérifications finales, et publication. L'agent ne peut ni pousser,
ni ouvrir de PR, ni toucher aux fichiers protégés.
"""
from __future__ import annotations

import datetime as dt
import json
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from claude_agent_sdk import (
    AgentDefinition,
    AssistantMessage,
    ClaudeAgentOptions,
    HookMatcher,
    ResultMessage,
    TextBlock,
    ToolUseBlock,
    query,
)

from . import github, prompts
from .app_runner import AppRunner, run
from .config import AppConfig
from .guardrails import make_guard
from .measure import crux, describe_field, gate, lighthouse
from .tools import READ_ONLY_TOOL_NAMES, TOOL_NAMES, build_tools, run_all_checks

READ_TOOLS = ["Read", "Glob", "Grep", "Bash", "TodoWrite", "Task", "WebSearch", "WebFetch"]
WRITE_TOOLS = ["Edit", "Write", "MultiEdit"]
DEVTOOLS = "chrome-devtools"


@dataclass
class RunResult:
    report: dict
    baseline: dict = field(default_factory=dict)
    final: dict = field(default_factory=dict)
    regressions: list[str] = field(default_factory=list)
    checks: dict = field(default_factory=dict)
    commits: list[dict] = field(default_factory=list)
    reverted: list[dict] = field(default_factory=list)
    visual: dict = field(default_factory=dict)
    field_data: dict | None = None
    cost_usd: float | None = None
    pr_url: str | None = None


def git(repo: Path, *args: str, check: bool = True) -> str:
    out = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True)
    if check and out.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} : {out.stderr.strip()}")
    return out.stdout.strip()


def subagents(extra_tools: list[str]) -> dict[str, AgentDefinition]:
    tools = ["Read", "Glob", "Grep", "Bash"] + READ_ONLY_TOOL_NAMES + extra_tools
    return {
        "perf-auditor": AgentDefinition(
            description="Audite la performance d'une ou plusieurs pages (Lighthouse, traces, lecture du "
                        "code et du bundle) et renvoie les problèmes classés par gain estimé. Ne modifie rien.",
            prompt="Tu es un expert performance web. Mesure, enregistre une trace si possible, lis le "
                   "bundle et le code, et renvoie une liste courte : cause dans le code (fichier:ligne), "
                   "preuve chiffrée, correctif proposé, gain estimé. Ne modifie aucun fichier.",
            tools=tools, model="inherit",
        ),
        "ui-reviewer": AgentDefinition(
            description="Revoit l'interface et l'accessibilité à partir de captures mobile/desktop et du "
                        "code des composants. Ne modifie rien.",
            prompt="Tu es un designer produit et expert accessibilité (WCAG 2.2 AA). Regarde les captures "
                   "en 390px et 1280px, lis les composants et les styles, et renvoie les problèmes "
                   "d'interface : ce qui gêne l'utilisateur, la preuve, le correctif précis dans le code, "
                   "en respectant le système de design existant. Ne modifie aucun fichier.",
            tools=tools, model="inherit",
        ),
        "critic": AgentDefinition(
            description="Relit le diff final comme un relecteur exigeant avant la PR : bugs, régressions "
                        "visuelles, changements hors sujet, code qui ne suit pas les conventions.",
            prompt="Tu relis `git diff` depuis la branche de base comme un relecteur senior. Signale tout "
                   "bug, régression, effet de bord, changement non justifié ou contraire aux conventions "
                   "du projet. Sois précis (fichier:ligne) et bref. Ne modifie aucun fichier.",
            tools=["Read", "Glob", "Grep", "Bash"], model="inherit",
        ),
    }


async def measure_pages(cfg: AppConfig, runner: AppRunner, out_dir: Path) -> dict:
    """Mesure indépendante de l'agent, page par page, en mobile."""
    if not runner.is_up():
        return {}
    res = {}
    for page in cfg.pages:
        url = cfg.url.rstrip("/") + "/" + page.lstrip("/")
        try:
            res[page] = await lighthouse(url, "mobile", cfg.lighthouse_runs, out_dir)
        except Exception as e:  # noqa: BLE001
            print(f"[app-improver] Mesure impossible pour {page} : {e}")
    return res


def render_pr_body(r: RunResult, mode: str) -> str:
    rep = r.report
    lines = [f"## Résumé\n\n{rep.get('summary', '')}\n"]
    if r.regressions:
        lines.append("## ⚠️ Régressions détectées par la contre-mesure\n")
        lines += [f"- {x}" for x in r.regressions]
        lines.append("")
    if r.baseline:
        lines.append("## Mesures Lighthouse indépendantes (mobile, médiane, avant → après)\n")
        lines.append("| Page | Perf | Accessibilité | Bonnes pratiques | SEO | LCP | TBT | CLS |\n"
                     "|---|---|---|---|---|---|---|---|")
        for page, b in r.baseline.items():
            a = r.final.get(page, {})

            def c(key, sub):
                return f"{b.get(sub, {}).get(key, '–')} → {a.get(sub, {}).get(key, '–')}"

            lines.append(
                f"| `{page}` | {c('performance', 'scores')} | {c('accessibility', 'scores')} | "
                f"{c('best-practices', 'scores')} | {c('seo', 'scores')} | {c('LCP', 'metrics')} | "
                f"{c('TBT', 'metrics')} | {c('CLS', 'metrics')} |"
            )
        spread = max((v.get("variance", {}).get("spread", 0) for v in r.baseline.values()), default=0)
        lines.append(f"\n_Bruit observé entre passes : ±{spread} points de score._\n")
    if r.field_data:
        lines.append("## Données terrain (CrUX, p75 28 jours)\n")
        lines.append(", ".join(f"{k} = {v}" for k, v in r.field_data.items() if k != "scope"))
        lines.append("\n_Le gain réel se confirmera sur le terrain dans les 28 jours suivant la mise en ligne._\n")
    if r.commits:
        lines.append("## Changements (un commit chacun, retirables séparément)\n")
        lines += [f"- `{c['sha']}` **{c['message']}** : {c['impact']}" for c in r.commits]
        lines.append("")
    elif rep.get("changes"):
        lines.append("## Changements\n")
        for ch in rep["changes"]:
            files = ", ".join(f"`{f}`" for f in ch.get("files", []))
            lines.append(f"- **{ch['description']}** ({files}) : {ch['impact']}")
        lines.append("")
    if r.reverted:
        lines.append("<details><summary>Pistes essayées puis annulées</summary>\n")
        lines += [f"- {c['message']} ({c['impact']})" for c in r.reverted]
        lines.append("\n</details>\n")
    if r.visual:
        lines.append("## Changement visuel\n")
        lines += [f"- {k} : {v:.1%} des pixels modifiés" for k, v in r.visual.items()]
        lines.append("\n_Captures avant/après dans l'artefact `app-improver-report` du workflow._\n")
    if rep.get("findings"):
        lines.append("<details><summary>Constats de l'audit</summary>\n")
        lines.append("| Gravité | Domaine | Problème | Preuve | Correctif |\n|---|---|---|---|---|")
        for f in rep["findings"]:
            cells = [str(f.get(k, "")).replace("|", "\\|").replace("\n", " ")
                     for k in ("severity", "area", "problem", "evidence", "fix")]
            lines.append("| " + " | ".join(cells) + " |")
        lines.append("\n</details>\n")
    if r.checks:
        lines.append("## Vérifications\n\n" + ", ".join(f"{k} {'✅' if v else '❌'}" for k, v in r.checks.items()) + "\n")
    if rep.get("follow_ups"):
        lines.append("## À suivre\n")
        lines += [f"- {x}" for x in rep["follow_ups"]]
        lines.append("")
    cost = f"{r.cost_usd:.2f} $" if r.cost_usd is not None else "inconnu"
    lines.append(f"---\n_Généré par App Improver (mode `{mode}`, coût ≈ {cost}). Relis chaque changement "
                 "avant de fusionner. Commente la PR avec `/app-improver` pour que l'agent applique "
                 "tes remarques._")
    return "\n".join(lines)


async def run_agent(
    repo: Path, mode: str, focus: str = "both", description: str = "",
    pr_number: int | None = None, open_pr: bool = True, verbose: bool = True,
) -> RunResult:
    repo = repo.resolve()
    cfg = AppConfig.load(repo)
    read_only = mode == "audit"
    out_dir = repo / ".app-improver"
    out_dir.mkdir(exist_ok=True)

    # Les rapports et mesures de l'outil ne doivent jamais finir dans un commit.
    exclude = repo / ".git" / "info" / "exclude"
    exclude.parent.mkdir(parents=True, exist_ok=True)
    if ".app-improver/" not in (exclude.read_text() if exclude.exists() else ""):
        with exclude.open("a") as f:
            f.write("\n.app-improver/\n")

    branch = None
    feedback = ""
    if not read_only:
        if git(repo, "status", "--porcelain"):
            raise RuntimeError("Le dépôt a des modifications non commitées. Commite ou stash d'abord.")
        if mode == "review":
            if not pr_number:
                raise RuntimeError("Le mode review demande --pr <numéro>.")
            branch, feedback = github.review_feedback(repo, pr_number)
            git(repo, "fetch", "origin", branch)
            git(repo, "checkout", "-B", branch, f"origin/{branch}")
        else:
            branch = f"{cfg.branch_prefix}/{mode}-{dt.datetime.now().strftime('%Y%m%d-%H%M')}"
            git(repo, "checkout", "-b", branch)
    start_sha = git(repo, "rev-parse", "HEAD")

    if cfg.install_cmd:
        run(cfg.install_cmd, repo)
    runner = AppRunner(repo, cfg)
    state: dict = {}
    start_msg = runner.start()
    if verbose:
        print(f"[app-improver] {start_msg}")

    try:
        # 1. Référence mesurée par le code, pas par l'agent.
        baseline = await measure_pages(cfg, runner, out_dir / "lighthouse")
        field_data = crux(cfg.production_url)
        memory = github.past_decisions(repo) if mode != "review" else ""

        extra = "\n\n".join(x for x in [
            f"État de l'appli au démarrage : {start_msg}",
            "Mesures de référence (mobile, médiane) :\n" + json.dumps(
                {p: {"scores": m["scores"], "metrics": m["metrics"], "bruit": m["variance"]["spread"],
                     "top_opportunities": [o["title"] for o in m["top_opportunities"][:5]]}
                 for p, m in baseline.items()},
                ensure_ascii=False, indent=1) if baseline else "",
            describe_field(field_data),
            memory,
        ] if x)

        prompt = {
            "audit": lambda: prompts.audit_prompt(cfg, focus, extra),
            "improve": lambda: prompts.improve_prompt(cfg, focus, extra),
            "build": lambda: prompts.build_prompt(cfg, description, extra),
            "review": lambda: prompts.review_prompt(cfg, pr_number or 0, feedback, extra),
        }[mode]()

        mcp_servers: dict = {"improver": build_tools(repo, cfg, runner, state)}
        devtools_allowed: list[str] = []
        if cfg.devtools_mcp:
            mcp_servers[DEVTOOLS] = {
                "type": "stdio", "command": "npx",
                "args": ["-y", "chrome-devtools-mcp@latest", "--headless", "--isolated"],
            }
            devtools_allowed = [f"mcp__{DEVTOOLS}"]

        own_tools = READ_ONLY_TOOL_NAMES if read_only else TOOL_NAMES
        options = ClaudeAgentOptions(
            model=cfg.model,
            effort=cfg.effort,
            thinking={"type": "adaptive"},
            system_prompt=prompts.SYSTEM,
            cwd=str(repo),
            mcp_servers=mcp_servers,
            allowed_tools=READ_TOOLS + own_tools + devtools_allowed + ([] if read_only else WRITE_TOOLS),
            disallowed_tools=(WRITE_TOOLS + [n for n in TOOL_NAMES if n not in own_tools]) if read_only else [],
            permission_mode="default" if read_only else "acceptEdits",
            hooks={"PreToolUse": [HookMatcher(matcher="Edit|Write|MultiEdit|NotebookEdit|Bash",
                                              hooks=[make_guard(repo, cfg, read_only)])]},
            agents=subagents(devtools_allowed),
            max_turns=cfg.max_turns,
            max_budget_usd=cfg.max_budget_usd,
            output_format={"type": "json_schema", "schema": prompts.REPORT_SCHEMA},
            setting_sources=["project"],  # respecte le CLAUDE.md du projet cible s'il existe
        )

        report: dict = {}
        cost = None
        async for msg in query(prompt=prompt, options=options):
            if isinstance(msg, AssistantMessage) and verbose:
                for block in msg.content:
                    if isinstance(block, TextBlock) and block.text.strip():
                        print(f"[agent] {block.text.strip()[:400]}")
                    elif isinstance(block, ToolUseBlock):
                        print(f"[outil] {block.name} {json.dumps(block.input, ensure_ascii=False)[:160]}")
            elif isinstance(msg, ResultMessage):
                cost = msg.total_cost_usd
                if msg.is_error and not msg.structured_output:
                    print(f"[app-improver] L'agent s'est arrêté : {msg.subtype} {msg.errors or ''}")
                report = msg.structured_output or {}
                if not report and msg.result:
                    try:
                        report = json.loads(msg.result)
                    except json.JSONDecodeError:
                        report = {"summary": msg.result}
        report.setdefault("title", f"App Improver : {mode}")
        report.setdefault("summary", "")

        # 2. Ce que l'agent a laissé sans l'enregistrer est écarté : seul ce qu'il a validé compte.
        if not read_only and git(repo, "status", "--porcelain"):
            print("[app-improver] Modifications non enregistrées par l'agent : écartées.")
            git(repo, "reset", "--hard", "HEAD")
            git(repo, "clean", "-fd", "-e", ".app-improver", check=False)

        # 3. Contre-mesure et vérifications indépendantes.
        final, regressions, checks = {}, [], state.get("checks", {})
        changed = not read_only and git(repo, "rev-parse", "HEAD") != start_sha
        if changed:
            runner.restart()
            final = await measure_pages(cfg, runner, out_dir / "lighthouse")
            for page, b in baseline.items():
                if page in final:
                    regressions += [f"`{page}` : {p}" for p in gate(b, final[page], cfg.budgets, cfg.max_score_drop)]
            checks = {k: v["ok"] for k, v in run_all_checks(repo, cfg).items()}
    finally:
        runner.stop()

    result = RunResult(
        report=report, baseline=baseline, final=final, regressions=regressions, checks=checks,
        commits=state.get("commits", []), reverted=state.get("reverted", []),
        visual=state.get("visual", {}), field_data=field_data, cost_usd=cost,
    )
    body_file = out_dir / f"report-{mode}.md"
    body_file.write_text(render_pr_body(result, mode), encoding="utf-8")
    (out_dir / f"report-{mode}.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    if read_only:
        return result
    if not changed:
        print("[app-improver] Aucun changement retenu : pas de PR.")
        if mode != "review":
            git(repo, "checkout", "-", check=False)
            git(repo, "branch", "-D", branch, check=False)
        return result

    blocked = bool(regressions) or not all(checks.values())
    if blocked:
        print("[app-improver] Régression ou vérification en échec : PR ouverte en brouillon.")
    if not open_pr:
        print(f"[app-improver] Commits gardés en local sur la branche {branch}.")
        return result

    git(repo, "push", "-u", "origin", branch)
    if mode == "review":
        github.comment_pr(repo, pr_number, body_file)
        result.pr_url = f"PR #{pr_number} mise à jour"
    else:
        result.pr_url = github.open_pr(repo, cfg.base_branch, branch, report["title"], body_file,
                                       draft=cfg.draft_pr or blocked)
    return result
