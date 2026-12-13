"""Mises à jour de dépendances sans risque, sans IA (à la manière de Renovate/Dependabot, tests en plus).

- Ne touche qu'aux versions autorisées par package.json (correctives et mineures, « wanted » de npm).
- Vérifications du projet (tests, build) avant ; si elles échouent déjà, on ne change rien.
- Tout d'un coup ; si ça casse, paquet par paquet, et on ne garde que ceux qui passent.
- Rapport : versions, failles connues avant → après, poids du build, majeures à faire à la main.
"""
from __future__ import annotations

import datetime as dt
import json
import subprocess
from pathlib import Path

from .config import AppConfig


def _npm(repo: Path, *args: str, timeout: int = 600) -> subprocess.CompletedProcess:
    return subprocess.run(["npm", *args], cwd=repo, capture_output=True, text=True, timeout=timeout)


def outdated(repo: Path) -> dict:
    """{paquet: {current, wanted, latest, type}} (npm renvoie le code 1 quand il y a du retard)."""
    p = _npm(repo, "outdated", "--json")
    try:
        data = json.loads(p.stdout or "{}")
    except ValueError:
        return {}
    out = {}
    for name, v in data.items():
        if isinstance(v, list):  # espaces de travail : une entrée par dépendant
            v = v[0]
        if v.get("current"):
            out[name] = {k: v.get(k) for k in ("current", "wanted", "latest", "type")}
    return out


def split(out: dict) -> tuple[dict, dict]:
    """(dans la plage autorisée, majeures à faire à la main)."""
    safe = {k: v for k, v in out.items() if v["wanted"] and v["wanted"] != v["current"]}
    major = {k: v for k, v in out.items() if v["latest"] and v["latest"] != v["wanted"]
             and v["latest"].split(".")[0] != (v["wanted"] or v["current"]).split(".")[0]}
    return safe, major


def beyond_range(out: dict) -> dict:
    """Versions mineures récentes exclues par la plage de package.json (ex. « ~4.17 » bloque 4.18)."""
    return {k: v for k, v in out.items() if v["latest"] and v["wanted"] and v["latest"] != v["wanted"]
            and v["latest"].split(".")[0] == v["wanted"].split(".")[0]}


def _checks(repo: Path, cfg: AppConfig) -> tuple[bool, str]:
    from .tools import run_all_checks
    res = run_all_checks(repo, cfg)
    failed = [k for k, v in res.items() if not v["ok"]]
    return not failed, "; ".join(f"{k} : {res[k]['output'][-300:]}" for k in failed)


def _git(repo: Path, *a: str) -> str:
    return subprocess.run(["git", *a], cwd=repo, capture_output=True, text=True).stdout.strip()


def _update(repo: Path, names: list[str]) -> bool:
    return _npm(repo, "update", "--no-audit", "--no-fund", *names).returncode == 0


def _installed(repo: Path, name: str) -> str | None:
    try:
        return json.loads((repo / "node_modules" / name / "package.json").read_text())["version"]
    except Exception:  # noqa: BLE001
        return None


def run_deps(repo: Path, open_pr: bool = True) -> dict:
    from . import github
    from .measure import bundle_stats
    from .security import npm_audit
    repo = repo.resolve()
    cfg = AppConfig.load(repo)
    if not (repo / "package-lock.json").exists():
        return {"error": "seuls les projets npm (package-lock.json) sont pris en charge pour l'instant"}
    if _git(repo, "status", "--porcelain"):
        return {"error": "le dépôt a des modifications non enregistrées"}
    ok, why = _checks(repo, cfg)
    if not ok:
        return {"error": f"vérifications déjà en échec avant toute mise à jour, rien n'est changé ({why[:300]})"}
    before = outdated(repo)
    safe, major = split(before)
    audit_b = npm_audit(repo)
    bundle_b = bundle_stats(repo / cfg.dist_dir) if cfg.dist_dir and (repo / cfg.dist_dir).is_dir() else None
    res = {"updated": {}, "refused": {}, "major": major, "beyond": beyond_range(before), "audit_before": audit_b}
    if not safe:
        res["message"] = "toutes les dépendances sont déjà à jour dans leur plage autorisée"
        return res
    branch = f"app-improver/deps-{dt.datetime.now():%Y%m%d-%H%M}"
    _git(repo, "checkout", "-b", branch)
    names = sorted(safe)
    kept: list[str] = []
    if _update(repo, names) and _checks(repo, cfg)[0]:
        kept = names
    else:
        _git(repo, "checkout", "--", ".")
        _npm(repo, "ci", "--no-audit", "--no-fund")
        for n in names:  # un par un : on garde ce qui passe
            if _update(repo, [n]):
                good, why = _checks(repo, cfg)
                if good:
                    kept.append(n)
                    _git(repo, "add", "-A")
                    _git(repo, "commit", "-qm", f"Met à jour {n} {safe[n]['current']} → {_installed(repo, n) or safe[n]['wanted']}")
                    continue
                res["refused"][n] = why[:200] or "vérifications en échec"
            else:
                res["refused"][n] = "npm update a échoué"
            _git(repo, "checkout", "--", ".")
            _npm(repo, "ci", "--no-audit", "--no-fund")
    if kept and _git(repo, "status", "--porcelain"):
        _git(repo, "add", "-A")
        _git(repo, "commit", "-qm", "Met à jour les dépendances (correctives et mineures) : " + ", ".join(kept))
    res["updated"] = {n: f"{safe[n]['current']} → {_installed(repo, n) or safe[n]['wanted']}" for n in kept}
    res["audit_after"] = npm_audit(repo)
    res["bundle_before"] = bundle_b
    res["bundle_after"] = bundle_stats(repo / cfg.dist_dir) if bundle_b else None
    out = repo / ".app-improver"
    out.mkdir(exist_ok=True)
    body = out / "report-deps.md"
    body.write_text(render(res), encoding="utf-8")
    res["branch"] = branch
    if not kept:
        _git(repo, "checkout", "-")
        _git(repo, "branch", "-D", branch)
        return res
    if open_pr:
        _git(repo, "push", "-u", "origin", branch)
        res["pr_url"] = github.open_pr(repo, cfg.base_branch, branch,
                                       f"Dépendances : {len(kept)} mise(s) à jour sans risque", body, draft=False)
    return res


def render(res: dict) -> str:
    lines = ["## App Improver · mises à jour de dépendances\n",
             "Seulement les versions correctives et mineures autorisées par `package.json`, vérifiées par les "
             "tests et le build du projet.\n"]
    if res.get("updated"):
        lines.append("| Paquet | Version |\n|---|---|")
        lines += [f"| `{n}` | {v} |" for n, v in res["updated"].items()]
    if res.get("refused"):
        lines.append("\n**Laissées de côté (cassaient une vérification)** :")
        lines += [f"- `{n}` : {w}" for n, w in res["refused"].items()]
    ab, aa = res.get("audit_before"), res.get("audit_after")
    if ab and aa:
        lines.append(f"\n**Failles connues (production)** : critiques {ab['critical']} → {aa['critical']}, "
                     f"hautes {ab['high']} → {aa['high']}, moyennes {ab['moderate']} → {aa['moderate']}")
    bb, ba = res.get("bundle_before"), res.get("bundle_after")
    if bb and ba:
        lines.append(f"\n**Poids du build (gzip)** : JS {bb['js_kb']} → {ba['js_kb']} Ko, CSS {bb['css_kb']} → {ba['css_kb']} Ko")
    if res.get("beyond"):
        lines.append("\n**Plus récentes mais exclues par la plage de `package.json`** (à élargir si une faille "
                     "n'est corrigée que là) : " + ", ".join(f"`{n}` {v['latest']}" for n, v in sorted(res["beyond"].items())))
    if res.get("major"):
        lines.append("\n<details><summary>Versions majeures disponibles (à faire à part : changements possibles)</summary>\n")
        lines += [f"- `{n}` {v['current']} → {v['latest']}" for n, v in sorted(res["major"].items())]
        lines.append("\n</details>")
    return "\n".join(lines) + "\n"
