"""Orchestration : mesure de référence, agent Claude, contre-mesure indépendante, puis PR.

Le code (pas l'agent) garde la main sur ce qui compte : branche, mesures de référence,
contrôle anti-régression, vérifications finales, et publication. L'agent ne peut ni pousser,
ni ouvrir de PR, ni toucher aux fichiers protégés.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import json
import shutil
import subprocess
import tempfile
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

from . import auth, github, prompts
from .interactions import describe as inp_describe, interactions_gate, measure_interactions, render_table as inp_table
from .security import describe as security_describe, render_table as security_table, security_audit, security_gate
from .seo import still_important
from .ux import describe as ux_describe, still_high, ux_audit, ux_gate, render_table as ux_table
from .journeys import describe as journeys_describe, gate as journeys_gate, load as load_journeys, render_table as journeys_table, run_journeys
from .visual import capture as visual_capture, compare as visual_compare, render_table as visual_table
from .seo import render_table as seo_table, seo_audit, seo_gate, summary_for_agent as seo_summary
from .app_runner import AppRunner, run
from .config import AppConfig
from .discover import discover_pages
from .guardrails import make_guard, make_lint_on_edit, make_session_log
from .measure import (slow_mobile, bundle_gate, bundle_stats, content_loss, content_snapshot, crux, describe_field, gate, lighthouse, parse_target,
                      target_status)

PLAYBOOKS = Path(__file__).parent / "playbooks"


def detect_stack(repo: Path) -> str:
    """Repère le framework pour orienter l'agent vers les bonnes recettes du guide performance."""
    pkg = repo / "package.json"
    if not pkg.exists():
        return ""
    try:
        deps = json.loads(pkg.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return ""
    names = {**deps.get("dependencies", {}), **deps.get("devDependencies", {})}
    found = [label for key, label in [
        ("next", "Next.js"), ("nuxt", "Nuxt"), ("@angular/core", "Angular"), ("astro", "Astro"),
        ("@sveltejs/kit", "SvelteKit"), ("@remix-run/react", "Remix"), ("vue", "Vue"), ("react", "React"),
        ("vite", "Vite"), ("tailwindcss", "Tailwind CSS"), ("@mui/material", "MUI"),
        ("@chakra-ui/react", "Chakra UI"), ("styled-components", "styled-components"),
    ] if key in names]
    return f"Pile technique détectée : {', '.join(found)}." if found else ""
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
    axe: dict = field(default_factory=dict)
    bundle_before: dict | None = None
    bundle_after: dict | None = None
    spec: str = ""
    start_sha: str = ""
    target_missing: list[str] | None = None
    rounds: int = 1
    models_used: list = field(default_factory=list)
    seo_before: dict | None = None
    inp_before: dict | None = None
    inp_after: dict | None = None
    seo_after: dict | None = None
    field_data: dict | None = None
    duration_s: float = 0.0
    cost_usd: float | None = None
    billing: str = ""
    pr_url: str | None = None
    security_before: dict | None = None
    security_after: dict | None = None
    slow_before: dict | None = None
    slow_after: dict | None = None
    ux_before: dict | None = None
    ux_after: dict | None = None
    factcheck: dict | None = None
    prod_errors: dict | None = None
    journeys_before: list | None = None
    journeys_after: list | None = None
    visual_diff: dict | None = None


def _pr_claim_and_diff(repo: Path, cfg, pr_number: int | None, description: str) -> tuple[str, str]:
    """Texte de la PR (ou description fournie) et diff de la branche courante par rapport à sa base."""
    claim = description
    if pr_number and not claim:
        pr = github.gh_api(repo, f"repos/{{owner}}/{{repo}}/pulls/{pr_number}") or {}
        claim = f"{pr.get('title', '')}\n\n{pr.get('body') or ''}" if isinstance(pr, dict) else ""
    base = f"origin/{cfg.base_branch}"
    diff = git(repo, "diff", f"{base}...HEAD", check=False) if pr_number else ""
    if not diff:
        diff = git(repo, "diff", "HEAD~1", "HEAD", check=False)
    return claim or "(pas de description)", diff[:12000]


def _pr_new_alerts(repo: Path, cfg, pr_number: int | None) -> str:
    """Alertes Semgrep que la PR ajoute (base contre branche), à la manière des relecteurs automatiques."""
    from .scanners import semgrep
    base = f"origin/{cfg.base_branch}" if pr_number else "HEAD~1"
    tmp = Path(tempfile.mkdtemp(prefix="app-improver-verify-"))
    try:
        if subprocess.run(["git", "worktree", "add", "--detach", str(tmp / "b"), base], cwd=repo,
                          capture_output=True).returncode:
            return ""
        sb, sa = semgrep(tmp / "b"), semgrep(repo)
    finally:
        subprocess.run(["git", "worktree", "remove", "--force", str(tmp / "b")], cwd=repo, capture_output=True)
        shutil.rmtree(tmp, ignore_errors=True)
    if not sb or not sa:
        return ""
    old = {f["key"] for f in sb["findings"]}
    new = [f for f in sa["findings"] if f["key"] not in old]
    if not new:
        return "\nSemgrep : la PR n'ajoute aucune alerte de sécurité dans le code.\n"
    return ("\nSemgrep, alertes AJOUTÉES par cette PR (vérifie chacune : vraie faille → bug de la PR, gravité "
            "selon l'impact ; valeur constante ou assainie → faux positif, ne la compte pas) :\n"
            + "\n".join(f"- [{f['severity']}] {f['path']}:{f['line']} {f['rule']} : {f['message']}" for f in new[:15]) + "\n")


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


def resolve_pages(cfg: AppConfig, runner: AppRunner) -> None:
    """pages = ["auto"] : on découvre les pages (sitemap + liens), une par type de page."""
    if cfg.pages == ["auto"]:
        cfg.pages = discover_pages(cfg.url, cfg.max_pages) if runner.is_up() else ["/"]
        print(f"[app-improver] Pages découvertes : {', '.join(cfg.pages)}")


AUTO_MODELS: dict[str, str] = {}  # banc de déc. 2026 : Sonnet suffit aussi pour build ; Opus en secours
DEFAULT_MODEL = "claude-sonnet-5-5"


def pick_model(cfg: AppConfig, mode: str) -> str:
    """Modèle effectif : choix explicite, sinon celui qui a eu le meilleur rapport qualité/prix au banc."""
    return cfg.model if cfg.model != "auto" else AUTO_MODELS.get(mode, DEFAULT_MODEL)


async def _agent_round(prompt: str, options: ClaudeAgentOptions, verbose: bool,
                       max_minutes: int = 0) -> tuple[dict, float | None, bool]:
    """Une passe de l'agent. Renvoie (rapport, coût, interrompue_par_le_temps)."""
    state: dict = {"report": {}, "cost": None}
    try:
        if max_minutes:
            async with asyncio.timeout(max_minutes * 60):
                await _consume(prompt, options, verbose, state)
        else:
            await _consume(prompt, options, verbose, state)
    except TimeoutError:
        print(f"[app-improver] Passe arrêtée après {max_minutes} min ; les changements déjà commités sont gardés.")
        return state["report"], state["cost"], True
    return state["report"], state["cost"], False


async def _consume(prompt: str, options: ClaudeAgentOptions, verbose: bool, state: dict) -> None:
    async for msg in query(prompt=prompt, options=options):
        if isinstance(msg, AssistantMessage) and verbose:
            for block in msg.content:
                if isinstance(block, TextBlock) and block.text.strip():
                    print(f"[agent] {block.text.strip()[:400]}")
                elif isinstance(block, ToolUseBlock):
                    print(f"[outil] {block.name} {json.dumps(block.input, ensure_ascii=False)[:160]}")
        elif isinstance(msg, ResultMessage):
            state["cost"] = msg.total_cost_usd
            if msg.is_error and not msg.structured_output:
                print(f"[app-improver] L'agent s'est arrêté : {msg.subtype} {msg.errors or ''}")
            report = dict(msg.structured_output or {})
            if not report and msg.result:
                try:
                    report = json.loads(msg.result)
                except json.JSONDecodeError:
                    report = {"summary": msg.result}
            state["report"] = report


async def _seo(cfg: AppConfig, runner: AppRunner) -> dict | None:
    if not runner.is_up():
        return None
    try:
        return await seo_audit(cfg.url, cfg.pages, production_url=cfg.production_url,
                                   private=bool(cfg.login))
    except Exception as e:  # noqa: BLE001
        print(f"[app-improver] Contrôle SEO impossible : {e}")
        return None


async def _journeys(repo: Path, cfg: AppConfig, runner: AppRunner) -> list | None:
    if not runner.is_up():
        return None
    try:
        return await run_journeys(cfg.url, load_journeys(repo, cfg))
    except Exception as e:  # noqa: BLE001
        print(f"[app-improver] Parcours impossibles à rejouer : {e}")
        return None


async def _ux(cfg: AppConfig, runner: AppRunner) -> dict | None:
    if not runner.is_up() or not cfg.pages:
        return None
    try:
        return await ux_audit(cfg.url, cfg.pages)
    except Exception as e:  # noqa: BLE001
        print(f"[app-improver] Contrôle interface et fonctions impossible : {e}")
        return None


async def _inp(cfg: AppConfig, runner: AppRunner) -> dict | None:
    if not cfg.interactions or not runner.is_up():
        return None
    try:
        return await measure_interactions(cfg.url, cfg.interactions, runs=3)
    except Exception as e:  # noqa: BLE001
        print(f"[app-improver] Mesure des interactions impossible : {e}")
        return None


async def measure_pages(cfg: AppConfig, runner: AppRunner, out_dir: Path) -> dict:
    """Mesure indépendante de l'agent, page par page, en mobile, avec un relevé du contenu visible."""
    if not runner.is_up():
        return {}
    if cfg.login and not await auth.login(cfg):  # après chaque redémarrage, la session peut avoir expiré
        # Mesurer quand même reviendrait à mesurer la page de connexion à la place de chaque écran, en
        # silence (vu sur une vraie appli) : on s'arrête avec la raison.
        raise RuntimeError(f"Connexion impossible, mesures annulées : {auth.STATE['error']}")
    res = {}
    for page in cfg.pages:
        url = cfg.url.rstrip("/") + "/" + page.lstrip("/")
        try:
            res[page] = await lighthouse(url, "mobile", cfg.lighthouse_runs, out_dir)
            res[page]["content"] = await content_snapshot(url)
        except Exception as e:  # noqa: BLE001
            print(f"[app-improver] Mesure impossible pour {page} : {e}")
    return res


async def confirmed_regressions(cfg: AppConfig, runner: AppRunner, baseline: dict, final: dict,
                                out_dir: Path) -> list[str]:
    """Une régression n'est retenue que si elle résiste à une nouvelle mesure en 3 passes.

    Le banc d'essai a montré qu'une seule passe Lighthouse peut faire perdre 9 points à une page
    que personne n'a touchée : sans confirmation, la PR partait en brouillon pour rien.
    """
    out: list[str] = []
    for page, b in baseline.items():
        if page in final:
            out += [f"`{page}` : {p}" for p in content_loss(b.get("content"), final[page].get("content"))]
    for page, b in baseline.items():
        if page not in final or not gate(b, final[page], cfg.budgets, cfg.max_score_drop):
            continue
        if not runner.is_up():
            runner.restart()
            if cfg.login:
                await auth.login(cfg)
        url = cfg.url.rstrip("/") + "/" + page.lstrip("/")
        try:
            again = await lighthouse(url, "mobile", max(3, cfg.lighthouse_runs), out_dir)
        except Exception:  # noqa: BLE001
            again = final[page]
        problems = gate(b, again, cfg.budgets, cfg.max_score_drop)
        again["content"] = final[page].get("content")
        final[page] = again
        out += [f"`{page}` : {p} (confirmé sur {again['variance']['runs']} passes)" for p in problems]
    return out


def render_pr_body(r: RunResult, mode: str) -> str:
    rep = r.report
    lines = [f"## Résumé\n\n{rep.get('summary', '')}\n"]
    if r.spec:
        lines.append(f"<details><summary>Spécification écrite avant de coder</summary>\n\n{r.spec}\n\n</details>\n")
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
    if r.inp_before:
        lines.append(inp_table(r.inp_before, r.inp_after))
    if r.seo_before:
        lines.append(seo_table(r.seo_before, r.seo_after))
    if r.slow_before:
        a = r.slow_after or {}
        lines.append(f"**Téléphone lent en 3G lente** (`{r.slow_before['page']}`) : premier affichage "
                     f"{r.slow_before['FCP_s']} → {a.get('FCP_s', '–')} s, plus gros élément "
                     f"{r.slow_before['LCP_s']} → {a.get('LCP_s', '–')} s\n")
    if r.ux_before:
        lines.append(ux_table(r.ux_before, r.ux_after))
    if r.visual_diff:
        lines.append(visual_table(r.visual_diff))
    if r.journeys_before or r.journeys_after:
        lines.append(journeys_table(r.journeys_before, r.journeys_after))
    if r.security_before:
        lines.append(security_table(r.security_before, r.security_after))
    from .prod import render_table as prod_table
    if prod_table(r.prod_errors):
        lines.append(prod_table(r.prod_errors))
    if r.bundle_before:
        a = r.bundle_after or {}
        lines.append(f"**Poids du build (gzip)** : JS {r.bundle_before['js_kb']} → {a.get('js_kb', '–')} Ko, "
                     f"CSS {r.bundle_before['css_kb']} → {a.get('css_kb', '–')} Ko\n")
    if r.axe:
        lines.append("**Accessibilité (axe-core)**, règles en échec à la dernière vérification : "
                     + ", ".join(f"`{p}` {n}" for p, n in r.axe.items()) + "\n")
    if r.field_data:
        lines.append("## Données terrain (CrUX, p75 28 jours)\n")
        lines.append(", ".join(f"{k} = {v}" for k, v in r.field_data.items() if k != "scope"))
        lines.append("\n_Le gain réel se confirmera sur le terrain dans les 28 jours suivant la mise en ligne._\n")
    from .factcheck import render as factcheck_render
    if factcheck_render(r.factcheck):
        lines.append(factcheck_render(r.factcheck))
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
        lines.append("<details open><summary>Constats de l'audit</summary>\n" if mode == "audit"
                     else "<details><summary>Constats de l'audit</summary>\n")
        lines.append("| # | Gravité | Domaine | Problème | Preuve | Correctif |\n|---|---|---|---|---|---|")
        for n, f in enumerate(rep["findings"], 1):
            cells = [str(f.get(k, "")).replace("|", "\\|").replace("\n", " ")
                     for k in ("severity", "area", "problem", "evidence", "fix")]
            lines.append(f"| {n} | " + " | ".join(cells) + " |")
        lines.append("\n</details>\n")
    if r.checks:
        lines.append("## Vérifications\n\n" + ", ".join(f"{k} {'✅' if v else '❌'}" for k, v in r.checks.items()) + "\n")
    if rep.get("follow_ups"):
        lines.append("## À suivre\n")
        lines += [f"- {x}" for x in rep["follow_ups"]]
        lines.append("")
    if r.target_missing is not None:
        lines.append("## Objectif chiffré\n")
        lines.append(("Atteint ✅" if not r.target_missing else "Pas encore atteint :\n" +
                      "\n".join(f"- {x}" for x in r.target_missing)) + f"\n\n_{r.rounds} passe(s) de l'agent._\n")
    if r.start_sha and r.final:
        lines.append("## Rejouer la vérification\n\nLes chiffres ci-dessus se vérifient sans IA ni coût, "
                     "depuis cette branche :\n\n```bash\n"
                     f"app-improver guard --base {r.start_sha[:12]}\n```\n")
    cost = f"{r.cost_usd:.2f} $" if r.cost_usd is not None else "inconnu"
    if r.billing == "abonnement":
        cost += " en équivalent API, pris sur les limites de l'abonnement Claude"
    lines.append(f"---\n_Généré par App Improver (mode `{mode}`, "
                 f"modèle{'s' if len(r.models_used) > 1 else ''} {' puis '.join(r.models_used) or '?'}, coût ≈ {cost}). Relis chaque changement "
                 "avant de fusionner. Commente la PR avec `/app-improver` pour que l'agent applique "
                 "tes remarques._")
    return "\n".join(lines)


async def run_agent(
    repo: Path, mode: str, focus: str = "both", description: str = "",
    pr_number: int | None = None, open_pr: bool = True, verbose: bool = True,
    issue_number: int | None = None, images: list[str] | None = None, selected: list[int] | None = None,
    target: str = "", overrides: dict | None = None,
) -> RunResult:
    import time as _time
    from .creds import select as select_credentials
    t0 = _time.time()
    billing = select_credentials()
    print(f"[app-improver] Identifiant Claude : {billing}.")
    repo = repo.resolve()
    cfg = AppConfig.load(repo)
    for k, v in (overrides or {}).items():
        setattr(cfg, k, v)
    read_only = mode in ("audit", "verify")
    goal = parse_target(target) if target else []
    out_dir = repo / ".app-improver"
    out_dir.mkdir(exist_ok=True)

    # Les rapports et mesures de l'outil ne doivent jamais finir dans un commit.
    exclude = repo / ".git" / "info" / "exclude"
    exclude.parent.mkdir(parents=True, exist_ok=True)
    if ".app-improver/" not in (exclude.read_text() if exclude.exists() else ""):
        with exclude.open("a") as f:
            f.write("\n.app-improver/\n")

    (out_dir / f"session-{mode}.jsonl").unlink(missing_ok=True)
    if mode == "build":
        (out_dir / "spec.md").unlink(missing_ok=True)
    branch = None
    feedback = ""
    if mode in ("improve", "build") and open_pr and cfg.max_open_prs:
        n = github.open_improver_prs(repo)
        if n is not None and n >= cfg.max_open_prs:
            raise RuntimeError(f"{n} PR d'App Improver attendent déjà une relecture (max_open_prs = "
                               f"{cfg.max_open_prs}). Relis-les d'abord.")
    if issue_number:
        description = github.issue_request(repo, issue_number) + ("\n\n" + description if description else "")
    chosen: list[dict] | None = None
    if selected:
        plan_file = out_dir / "report-audit.json"
        if not plan_file.exists():
            raise RuntimeError("Pas d'audit à reprendre : lance d'abord `app-improver audit`.")
        findings = json.loads(plan_file.read_text(encoding="utf-8")).get("findings", [])
        chosen = [findings[i - 1] for i in selected if 0 < i <= len(findings)]
        if not chosen:
            raise RuntimeError(f"Aucun des numéros {selected} ne correspond à un constat de l'audit.")
    if not read_only:
        if git(repo, "status", "--porcelain"):
            raise RuntimeError("Le dépôt a des modifications non commitées. Commite ou stash d'abord.")
        if mode == "review" and not open_pr and description:
            # Revue hors GitHub (banc d'essai) : les commentaires sont fournis directement.
            branch, feedback = f"{cfg.branch_prefix}/review-local", description
            git(repo, "checkout", "-b", branch)
        elif mode == "review":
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
        resolve_pages(cfg, runner)
        baseline = await measure_pages(cfg, runner, out_dir / "lighthouse")
        bundle_before = bundle_stats(repo / cfg.dist_dir) if cfg.dist_dir else None
        seo_before = await _seo(cfg, runner)
        seo_after = None
        inp_before = await _inp(cfg, runner)
        inp_after = None
        sec_before = await asyncio.to_thread(security_audit, repo, cfg.url, cfg.production_url) if cfg.security else None
        from .prod import describe as prod_describe, production_errors
        try:
            prod_err = await production_errors(cfg) if mode in ("audit", "improve") else None
        except Exception as e:  # noqa: BLE001
            print(f"[app-improver] Erreurs de production non lues : {e}")
            prod_err = None
        state["prod_errors"] = prod_err
        sec_after = None
        ux_before = await _ux(cfg, runner) if cfg.ux else None
        ux_after = None
        jr_before = await _journeys(repo, cfg, runner)
        jr_after = None
        vis_dir = out_dir / "visuel"
        do_visual = cfg.visual and mode not in ("audit", "review", "verify") and runner.is_up() and bool(cfg.pages)
        if do_visual:
            try:
                await visual_capture(cfg.url, cfg.pages, vis_dir, "before")
                await visual_capture(cfg.url, cfg.pages, vis_dir, "before2")  # pour isoler le bruit
            except Exception as e:  # noqa: BLE001
                print(f"[app-improver] Captures de référence impossibles : {e}")
                do_visual = False
        visual_diff = None
        slow_before = await slow_mobile(cfg.url, cfg.pages[0]) if cfg.slow_mobile and cfg.pages and mode != "review" else None
        slow_after = None
        rules_path = repo / cfg.rules_file
        rules = rules_path.read_text(encoding="utf-8")[:8000] if rules_path.exists() else ""
        memory_path = repo / cfg.memory_file
        lessons_before = memory_path.read_text(encoding="utf-8")[-6000:] if memory_path.exists() else ""
        field_data = crux(cfg.production_url)
        memory = github.past_decisions(repo) if mode != "review" else ""

        extra = "\n\n".join(x for x in [
            f"État de l'appli au démarrage : {start_msg}",
            detect_stack(repo),
            f"Leçons des passes précédentes sur ce projet :\n{lessons_before}" if lessons_before else "",
            "Mesures de référence (mobile, médiane) :\n" + json.dumps(
                {p: {"scores": m["scores"], "metrics": m["metrics"], "bruit": m["variance"]["spread"],
                     "top_opportunities": [o["title"] for o in m["top_opportunities"][:5]]}
                 for p, m in baseline.items()},
                ensure_ascii=False, indent=1) if baseline else "",
            describe_field(field_data),
(f"Domaine public du site : {cfg.production_url} (pour canonical, sitemap, og:url)." if cfg.production_url
             else "Domaine public du site inconnu : n'invente pas de domaine pour canonical ou sitemap ; "
                  "signale-le dans follow_ups (réglage production_url)."),
            inp_describe(inp_before) + "\nLighthouse ne voit pas ces lenteurs : remesure-les avec "
            "measure_interactions." if inp_before else "",
            "Contrôle SEO technique au départ (outil seo_check) :\n" + seo_summary(seo_before, 25) if seo_before else "",
            security_describe(sec_before),
            prod_describe(prod_err),
            ux_describe(ux_before, fix=mode not in ("audit", "review", "verify")),
            journeys_describe(jr_before) if mode != "review" else "",
            (f"Téléphone d'entrée de gamme en 3G lente ({slow_before['page']}) : premier affichage {slow_before['FCP_s']} s, "
             f"plus gros élément {slow_before['LCP_s']} s. Le poids des pages et le nombre d'allers-retours réseau "
             "y comptent bien plus qu'en 4G.") if slow_before else "",
            f"Poids du build au départ (gzip) : {json.dumps(bundle_before, ensure_ascii=False)}" if bundle_before else "",
            memory,
        ] if x)

        prompt = {
            "audit": lambda: prompts.audit_prompt(cfg, focus, extra),
            "improve": lambda: prompts.improve_prompt(cfg, focus, extra, chosen, target),
            "build": lambda: prompts.build_prompt(cfg, description, extra,
                                                  [str(Path(i).resolve()) for i in images or []]),
            "review": lambda: prompts.review_prompt(cfg, pr_number or 0, feedback, extra),
            "verify": lambda: prompts.verify_prompt(cfg, pr_number or 0, *_pr_claim_and_diff(repo, cfg, pr_number, description),
                                                    extra + _pr_new_alerts(repo, cfg, pr_number)),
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
            model=pick_model(cfg, mode),
            effort=cfg.effort,
            thinking={"type": "adaptive"},
            system_prompt=prompts.system(str(PLAYBOOKS)) + (
                f"\n\nConsignes propres à ce projet ({cfg.rules_file}), à respecter :\n{rules}" if rules else ""),
            cwd=str(repo),
            add_dirs=[str(PLAYBOOKS)],
            mcp_servers=mcp_servers,
            allowed_tools=READ_TOOLS + own_tools + devtools_allowed + ([] if read_only else WRITE_TOOLS),
            disallowed_tools=(WRITE_TOOLS + [n for n in TOOL_NAMES if n not in own_tools]) if read_only else [],
            permission_mode="default" if read_only else "acceptEdits",
            hooks={
                "PreToolUse": [
                    HookMatcher(matcher="Edit|Write|MultiEdit|NotebookEdit|Bash",
                                hooks=[make_guard(repo, cfg, read_only)]),
                    HookMatcher(matcher=None, hooks=[make_session_log(out_dir / f"session-{mode}.jsonl")]),
                ],
                "PostToolUse": [HookMatcher(matcher="Edit|Write|MultiEdit",
                                            hooks=[make_lint_on_edit(repo, cfg)])],
            },
            agents=subagents(devtools_allowed),
            max_turns=cfg.max_turns,
            max_budget_usd=cfg.max_budget_usd,
            max_buffer_size=32 * 1024 * 1024,  # captures et rapports volumineux (défaut 1 Mo : plantage au banc)
            output_format={"type": "json_schema", "schema": prompts.REPORT_SCHEMA},
            setting_sources=["project"],  # respecte le CLAUDE.md du projet cible s'il existe
        )

        report: dict = {}
        cost = 0.0
        rounds = 0
        escalated = False
        models_used = [pick_model(cfg, mode)]
        final, regressions, checks, bundle_after, missing = {}, [], state.get("checks", {}), None, []
        changed = False
        while True:
            rounds += 1
            round_report, round_cost, timed_out = await _agent_round(prompt, options, verbose, cfg.max_minutes)
            cost += round_cost or 0.0
            # On garde les constats et leçons de toutes les passes.
            for k in ("findings", "changes", "follow_ups", "lessons"):
                round_report[k] = report.get(k, []) + round_report.get(k, [])
            report = {**report, **round_report}

            # 2. Ce que l'agent a laissé sans l'enregistrer est écarté : seul ce qu'il a validé compte.
            if not read_only and git(repo, "status", "--porcelain"):
                print("[app-improver] Modifications non enregistrées par l'agent : écartées.")
                git(repo, "reset", "--hard", "HEAD")
                git(repo, "clean", "-fd", "-e", ".app-improver", check=False)

            # 3. Contre-mesure indépendante.
            head_before_round = state.get("_last_head", start_sha)
            head = git(repo, "rev-parse", "HEAD")
            changed = not read_only and head != start_sha
            # Montée en gamme : la passe n'a rien produit d'utile (rien commité alors qu'il y avait des
            # constats, ou arrêtée par le temps) → une seule passe de secours avec le modèle plus fort.
            stuck = not read_only and head == head_before_round and (round_report.get("findings") or timed_out)
            if stuck and not escalated and cfg.escalate_model and cfg.escalate_model != options.model \
                    and rounds < cfg.max_rounds + 1:
                escalated = True
                options.model = cfg.escalate_model
                models_used.append(cfg.escalate_model)
                print(f"[app-improver] Passe sans résultat : nouvelle tentative avec {cfg.escalate_model}.")
                prompt = prompts.improve_prompt(cfg, focus, extra, None, target) + (
                    "\n\nUne première passe n'a rien pu valider. Constats déjà faits (à reprendre, sans tout "
                    "re-auditer) :\n" + json.dumps(round_report.get("findings", [])[:12], ensure_ascii=False)) \
                    if mode == "improve" else prompt
                continue
            if not changed:
                break
            runner.restart()
            final = await measure_pages(cfg, runner, out_dir / "lighthouse")
            missing = target_status(goal, final) if goal else []
            progressed = head != head_before_round
            state["_last_head"] = head
            if not goal or not missing or not progressed or rounds >= cfg.max_rounds:
                break
            print(f"[app-improver] Objectif pas encore atteint ({len(missing)} écart(s)) : nouvelle passe.")
            prompt = prompts.improve_prompt(cfg, focus, extra, None, target) + (
                f"\n\nPasse {rounds + 1}. Ce qui est déjà commité reste. Mesures actuelles :\n"
                + json.dumps({p: {"scores": m["scores"], "metrics": m["metrics"]} for p, m in final.items()},
                             ensure_ascii=False) + "\nÉcarts restants :\n" + "\n".join(missing))

        report.setdefault("title", f"App Improver : {mode}")
        report.setdefault("summary", "")
        async def gates():
            regs = await confirmed_regressions(cfg, runner, baseline, final, out_dir / "lighthouse")
            chk = {k: v["ok"] for k, v in run_all_checks(repo, cfg).items()}
            b_after = None
            if cfg.dist_dir:
                b_after = bundle_stats(repo / cfg.dist_dir)
                regs += bundle_gate(bundle_before, b_after, cfg.budgets)
            s_after = await _seo(cfg, runner)
            regs += seo_gate(seo_before, s_after)
            i_after = await _inp(cfg, runner)
            regs += interactions_gate(inp_before, i_after)
            nonlocal sec_after
            if cfg.security:
                sec_after = await asyncio.to_thread(security_audit, repo, cfg.url, cfg.production_url)
                regs += security_gate(sec_before, sec_after)
            nonlocal ux_after, jr_after
            jr_after = await _journeys(repo, cfg, runner)
            regs += journeys_gate(jr_before, jr_after)
            if ux_before is not None:
                ux_after = await _ux(cfg, runner)
                regs += ux_gate(ux_before, ux_after)
            return regs, chk, b_after, s_after, i_after

        if changed:
            regressions, checks, bundle_after, seo_after, inp_after = await gates()
            # 3 bis. Passe de réparation : les garde-fous ont trouvé une régression confirmée ou un test
            # cassé. Plutôt que d'ouvrir une PR bloquée, l'agent a une chance de la corriger lui-même
            # (sans annuler ce qui lui était demandé), puis tout est remesuré.
            unfixed = (still_high(ux_before, ux_after) + still_important(seo_before, seo_after)) if mode == "improve" else []
            if (regressions or not all(checks.values()) or unfixed) and cfg.repair_round:
                rounds += 1
                print(f"[app-improver] {len(regressions)} régression(s) détectée(s) : passe de réparation.")
                failing = [k for k, ok in checks.items() if not ok]
                repair = prompts.repair_prompt(mode, regressions, failing, description if mode == "build" else "", unfixed)
                head_before_repair = git(repo, "rev-parse", "HEAD")
                round_report, round_cost, _ = await _agent_round(repair, options, verbose, cfg.max_minutes)
                cost += round_cost or 0.0
                for k in ("findings", "changes", "follow_ups", "lessons"):
                    report[k] = report.get(k, []) + round_report.get(k, [])
                if git(repo, "status", "--porcelain"):
                    git(repo, "reset", "--hard", "HEAD")
                    git(repo, "clean", "-fd", "-e", ".app-improver", check=False)
                if git(repo, "rev-parse", "HEAD") != head_before_repair:
                    runner.restart()
                    final = await measure_pages(cfg, runner, out_dir / "lighthouse")
                    regressions, checks, bundle_after, seo_after, inp_after = await gates()
                    print(f"[app-improver] Après réparation : {len(regressions)} régression(s).")
            if slow_before:
                slow_after = await slow_mobile(cfg.url, slow_before["page"])
            if do_visual:
                try:
                    await visual_capture(cfg.url, cfg.pages, vis_dir, "after")
                    visual_diff = visual_compare(vis_dir, cfg.pages)
                except Exception as e:  # noqa: BLE001
                    print(f"[app-improver] Comparaison visuelle impossible : {e}")
            # 3 ter. Les parcours deviennent de vrais tests Playwright du projet (s'il utilise @playwright/test).
            from .journeys import SPEC, export as export_tests
            if mode in ("improve", "build") and export_tests(repo, cfg) and git(repo, "status", "--porcelain", SPEC):
                git(repo, "add", SPEC)
                git(repo, "commit", "-m", "Tests Playwright générés à partir des parcours utilisateur")
            # 4. Mémoire : les leçons rejoignent le dépôt via la PR, donc relues par un humain.
            if report.get("lessons"):
                memory_path.parent.mkdir(parents=True, exist_ok=True)
                with memory_path.open("a", encoding="utf-8") as f:
                    if not lessons_before:
                        f.write("# Mémoire d'App Improver\n\nLeçons apprises sur ce projet, relues dans chaque PR. "
                                "Supprime celles qui sont fausses.\n")
                    f.write(f"\n## {dt.date.today().isoformat()} ({mode})\n")
                    f.writelines(f"- {x}\n" for x in report["lessons"])
                git(repo, "add", str(memory_path))
                git(repo, "commit", "-m", "Mémoire d'App Improver : leçons de cette passe")
        # 5. Vérification des affirmations : chiffres confrontés à la contre-mesure, fichiers et lignes cités
        # confrontés au dépôt. Si le rapport se trompe, l'agent le corrige (rapport seulement), puis on revérifie.
        from .factcheck import accept_fix, factcheck as _factcheck, repair_note
        fc = _factcheck(repo, report, final, state.get("commits", []), start_sha)
        if (fc["claims_bad"] or fc["refs_bad"]) and cfg.repair_round and report:
            print(f"[app-improver] {len(fc['claims_bad']) + len(fc['refs_bad'])} affirmation(s) non confirmée(s) : correction du rapport.")
            fixed, fix_cost, _ = await _agent_round(repair_note(fc), options, verbose, 5)
            cost += fix_cost or 0.0
            report.update(accept_fix(report, fixed))
            if git(repo, "status", "--porcelain"):
                git(repo, "reset", "--hard", "HEAD")
            fc = _factcheck(repo, report, final, state.get("commits", []), start_sha)
        state["factcheck"] = fc
    finally:
        runner.stop()

    result = RunResult(
        report=report, baseline=baseline, final=final, regressions=regressions, checks=checks,
        commits=state.get("commits", []), reverted=state.get("reverted", []),
        visual=state.get("visual", {}), axe=state.get("axe", {}), field_data=field_data, cost_usd=cost, billing=billing,
        bundle_before=bundle_before, bundle_after=bundle_after, seo_before=seo_before, seo_after=seo_after, inp_before=inp_before, inp_after=inp_after,
        security_before=sec_before, security_after=sec_after, slow_before=slow_before, slow_after=slow_after,
        ux_before=ux_before, ux_after=ux_after, factcheck=state.get("factcheck"), prod_errors=state.get("prod_errors"), journeys_before=jr_before, journeys_after=jr_after, visual_diff=visual_diff,
        duration_s=round(_time.time() - t0, 1),
        start_sha=start_sha, target_missing=missing if goal else None, rounds=rounds, models_used=models_used,
        spec=(out_dir / "spec.md").read_text(encoding="utf-8")[:6000] if (mode == "build" and (out_dir / "spec.md").exists()) else "",
    )
    body_file = out_dir / f"report-{mode}.md"
    body_file.write_text(render_pr_body(result, mode), encoding="utf-8")
    if result.baseline and mode != "review":
        from .report import render as render_client
        (out_dir / "bilan.html").write_text(render_client(result, repo.resolve().name, mode), encoding="utf-8")
    (out_dir / f"report-{mode}.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    if mode == "verify":
        icon = {"verifiee": "✅ Vérifiée", "partielle": "🟡 Vérifiée en partie", "bugs": "❌ Bugs trouvés",
                "impossible": "⚪ Impossible à vérifier"}.get(report.get("verdict", ""), "⚪ Sans verdict")
        body_file.write_text(f"## App Improver · vérification de la PR : {icon}\n\n" + body_file.read_text(encoding="utf-8"),
                             encoding="utf-8")
        if pr_number and open_pr:
            github.comment_pr(repo, pr_number, body_file)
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
        if issue_number and result.pr_url:
            github.comment_issue(repo, issue_number, f"App Improver a ouvert une PR pour cette demande : {result.pr_url}")
    return result
