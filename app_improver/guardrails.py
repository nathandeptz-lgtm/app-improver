"""Garde-fous appliqués à chaque appel d'outil de l'agent (hook PreToolUse)."""
from __future__ import annotations

import fnmatch
import re
from pathlib import Path

from .config import AppConfig

BLOCKED_BASH = [
    (r"\bgit\s+(commit|push|reset\s+--hard|rebase|checkout\s+-B|branch\s+-D|tag)\b", "git est géré par l'outil"),
    (r"\bgh\s+(pr|release|repo)\b", "les PR sont ouvertes par l'outil"),
    (r"\brm\s+-[a-zA-Z]*r[a-zA-Z]*f?\s+(/|~|\.\.?)(\s|$)", "suppression récursive dangereuse"),
    (r"\b(curl|wget)\b[^|]*\|\s*(ba|z)?sh\b", "exécution d'un script téléchargé"),
    (r"\bnpm\s+publish\b|\bnpx\s+.*\bdeploy\b|\bvercel\b.*--prod", "publication ou déploiement"),
    (r"\b(printenv|env)\b\s*$|cat\s+[^|]*\.env", "lecture de secrets"),
]


def _deny(reason: str) -> dict:
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": f"Bloqué par les garde-fous d'App Improver : {reason}",
        }
    }


def make_guard(repo: Path, cfg: AppConfig, read_only: bool):
    repo = repo.resolve()

    def protected(path_str: str) -> str | None:
        p = Path(path_str)
        p = (repo / p).resolve() if not p.is_absolute() else p.resolve()
        try:
            rel = p.relative_to(repo).as_posix()
        except ValueError:
            return "fichier hors du dépôt"
        if rel.startswith(".git/"):
            return "dossier .git"
        for pat in cfg.protected_paths:
            if fnmatch.fnmatch(rel, pat) or fnmatch.fnmatch(p.name, pat):
                return f"fichier protégé ({pat})"
        return None

    async def guard(input_data, tool_use_id, context):
        name = input_data.get("tool_name", "")
        args = input_data.get("tool_input", {}) or {}
        if name in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
            if read_only:
                return _deny("mode audit, aucune modification autorisée")
            path = args.get("file_path") or args.get("notebook_path") or ""
            why = protected(path)
            if why:
                return _deny(f"{why} : {path}")
        elif name == "Bash":
            cmd = args.get("command", "")
            for pattern, why in BLOCKED_BASH:
                if re.search(pattern, cmd):
                    return _deny(why)
        return {}

    return guard


def make_lint_on_edit(repo: Path, cfg: AppConfig):
    """Après chaque modification, lint du fichier touché et retour immédiat à l'agent
    (idée d'Aider et SWE-agent : une erreur vue tout de suite coûte moins qu'une erreur vue au build)."""
    import asyncio
    import shlex

    async def hook(input_data, tool_use_id, context):
        if not cfg.lint_file_cmd:
            return {}
        path = (input_data.get("tool_input") or {}).get("file_path", "")
        if not path or not re.search(r"\.(jsx?|tsx?|mjs|cjs|vue|svelte|astro|html|css|scss|py)$", path):
            return {}
        cmd = cfg.lint_file_cmd.replace("{file}", shlex.quote(path))
        proc = await asyncio.create_subprocess_shell(
            cmd, cwd=repo, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT
        )
        try:
            out, _ = await asyncio.wait_for(proc.communicate(), timeout=60)
        except asyncio.TimeoutError:
            proc.kill()
            return {}
        if proc.returncode == 0:
            return {}
        return {"hookSpecificOutput": {
            "hookEventName": "PostToolUse",
            "additionalContext": f"Le lint signale des erreurs dans {path} ; corrige-les avant de continuer :\n"
                                 + out.decode(errors="replace")[-3000:],
        }}

    return hook


def make_session_log(log_path: Path):
    """Journal de chaque appel d'outil (idée des journaux de session de Copilot coding agent),
    pour comprendre après coup ce que l'agent a fait. Gardé dans l'artefact du workflow."""
    import json
    import time

    log_path.parent.mkdir(parents=True, exist_ok=True)

    async def hook(input_data, tool_use_id, context):
        entry = {
            "t": time.strftime("%H:%M:%S"),
            "tool": input_data.get("tool_name"),
            "input": json.dumps(input_data.get("tool_input"), ensure_ascii=False)[:500],
        }
        with log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return {}

    return hook
