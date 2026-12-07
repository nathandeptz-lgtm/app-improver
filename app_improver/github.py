"""Tout ce qui touche à GitHub, via la CLI `gh` (authentifiée par GH_TOKEN en CI)."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

LABEL = "app-improver"


def gh_api(repo: Path, path: str, *extra: str) -> object | None:
    p = subprocess.run(["gh", "api", path, *extra], cwd=repo, capture_output=True, text=True)
    if p.returncode != 0:
        return None
    try:
        return json.loads(p.stdout or "null")
    except json.JSONDecodeError:
        return None


def past_decisions(repo: Path, limit: int = 30) -> str:
    """Mémoire entre les passes : ce que les humains ont accepté ou refusé, et pourquoi.

    Évite le défaut classique des agents planifiés qui reproposent chaque semaine la même PR refusée.
    """
    pulls = gh_api(repo, f"repos/{{owner}}/{{repo}}/pulls?state=closed&per_page={limit}")
    if not isinstance(pulls, list):
        return ""
    merged, rejected = [], []
    for pr in pulls:
        if LABEL not in {lb.get("name") for lb in pr.get("labels", [])} and not pr.get("head", {}).get("ref", "").startswith(LABEL):
            continue
        if pr.get("merged_at"):
            merged.append(f"- #{pr['number']} {pr['title']}")
        else:
            reason = ""
            comments = gh_api(repo, f"repos/{{owner}}/{{repo}}/issues/{pr['number']}/comments?per_page=5")
            if isinstance(comments, list) and comments:
                reason = " — dernier commentaire : " + comments[-1].get("body", "")[:200].replace("\n", " ")
            rejected.append(f"- #{pr['number']} {pr['title']}{reason}")
    if not merged and not rejected:
        return ""
    out = ["Historique des PR d'App Improver sur ce dépôt :"]
    if merged:
        out += ["Acceptées (ce style de changement plaît) :", *merged[:10]]
    if rejected:
        out += ["Refusées (ne repropose pas la même chose sans élément nouveau) :", *rejected[:10]]
    return "\n".join(out)


def review_feedback(repo: Path, number: int) -> tuple[str, str]:
    """Renvoie (branche de la PR, commentaires à traiter)."""
    pr = gh_api(repo, f"repos/{{owner}}/{{repo}}/pulls/{number}")
    if not isinstance(pr, dict):
        raise RuntimeError(f"PR #{number} introuvable (gh est-il authentifié ?)")
    if pr.get("head", {}).get("repo", {}).get("full_name") != pr.get("base", {}).get("repo", {}).get("full_name"):
        raise RuntimeError("PR venant d'un fork : App Improver ne pousse pas sur la branche d'un fork.")
    parts = []
    for rv in gh_api(repo, f"repos/{{owner}}/{{repo}}/pulls/{number}/reviews?per_page=50") or []:
        if rv.get("body"):
            parts.append(f"[revue de {rv['user']['login']}, {rv.get('state')}] {rv['body']}")
    for c in gh_api(repo, f"repos/{{owner}}/{{repo}}/pulls/{number}/comments?per_page=100") or []:
        parts.append(f"[{c['user']['login']} sur {c.get('path')}:{c.get('line') or c.get('original_line')}] {c['body']}")
    for c in gh_api(repo, f"repos/{{owner}}/{{repo}}/issues/{number}/comments?per_page=100") or []:
        if c["user"].get("type") == "Bot":
            continue
        parts.append(f"[{c['user']['login']}] {c['body']}")
    return pr["head"]["ref"], "\n\n".join(parts) or "(aucun commentaire)"


def open_pr(repo: Path, base: str, branch: str, title: str, body_file: Path, draft: bool) -> str | None:
    args = ["gh", "pr", "create", "--base", base, "--head", branch, "--title", title, "--body-file", str(body_file)]
    if draft:
        args.append("--draft")
    p = subprocess.run([*args, "--label", LABEL], cwd=repo, capture_output=True, text=True)
    if p.returncode != 0 and "label" in p.stderr.lower():
        p = subprocess.run(args, cwd=repo, capture_output=True, text=True)
    if p.returncode != 0:
        print(f"[app-improver] Impossible d'ouvrir la PR : {p.stderr.strip()}")
        return None
    return p.stdout.strip().splitlines()[-1]


def comment_pr(repo: Path, number: int, body_file: Path) -> None:
    subprocess.run(["gh", "pr", "comment", str(number), "--body-file", str(body_file)],
                   cwd=repo, capture_output=True, text=True)


def issue_request(repo: Path, number: int) -> str:
    """Texte d'une issue (titre + description + commentaires), pour le mode build depuis une issue."""
    issue = gh_api(repo, f"repos/{{owner}}/{{repo}}/issues/{number}")
    if not isinstance(issue, dict):
        raise RuntimeError(f"Issue #{number} introuvable (gh est-il authentifié ?)")
    parts = [f"Issue #{number} : {issue.get('title', '')}", issue.get("body") or ""]
    for c in gh_api(repo, f"repos/{{owner}}/{{repo}}/issues/{number}/comments?per_page=30") or []:
        if c["user"].get("type") != "Bot":
            parts.append(f"[{c['user']['login']}] {c['body']}")
    return "\n\n".join(p for p in parts if p)


def open_improver_prs(repo: Path) -> int | None:
    pulls = gh_api(repo, "repos/{owner}/{repo}/pulls?state=open&per_page=100")
    if not isinstance(pulls, list):
        return None
    return sum(1 for pr in pulls if pr.get("head", {}).get("ref", "").startswith(LABEL)
               or LABEL in {lb.get("name") for lb in pr.get("labels", [])})


def comment_issue(repo: Path, number: int, body: str) -> None:
    subprocess.run(["gh", "api", f"repos/{{owner}}/{{repo}}/issues/{number}/comments", "-f", f"body={body}"],
                   cwd=repo, capture_output=True, text=True)
