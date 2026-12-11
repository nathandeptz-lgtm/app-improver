"""Analyse du code par des outils reconnus du marché, sans IA : Semgrep (failles et secrets) et Knip (code mort).

- Semgrep : règles embarquées (rules/semgrep-web.yml, sans réseau) + paquets officiels de la
  communauté (p/javascript, p/typescript, p/react, p/secrets) quand le registre est joignable (CI).
- Knip : fichiers, dépendances et exports inutilisés d'un projet JS/TS (gain de poids et de clarté).

Le garde-fou ne bloque que les problèmes NOUVEAUX : une PR qui introduit une faille ou un secret
est refusée, l'existant est seulement signalé à l'agent.
"""
from __future__ import annotations

import json
import re
import os
import shutil
import subprocess
from pathlib import Path

RULES = Path(__file__).parent / "rules" / "semgrep-web.yml"
REGISTRY = ("p/javascript", "p/typescript", "p/react", "p/secrets")
SEV = {"ERROR": "haute", "WARNING": "moyenne", "INFO": "basse"}
EXCLUDE = ("node_modules", "dist", "build", ".next", ".nuxt", ".svelte-kit", "coverage", ".app-improver",
           "vendor", "*.min.js", "public/vendor")


def _semgrep_bin() -> str | None:
    return shutil.which("semgrep")


def _configs() -> list[str]:
    cfgs = [str(RULES)]
    extra = os.environ.get("APP_IMPROVER_SEMGREP_CONFIGS")
    if extra is not None:
        cfgs += [c for c in extra.split(",") if c.strip()]
    elif os.environ.get("GITHUB_ACTIONS") == "true":
        cfgs += list(REGISTRY)
    return cfgs


def _run_semgrep(repo: Path, configs: list[str]) -> dict | None:
    cmd = [_semgrep_bin(), "scan", "--json", "--quiet", "--metrics=off", "--disable-version-check",
           "--timeout", "20", "--max-target-bytes", "800000"]
    for c in configs:
        cmd += ["--config", c]
    for e in EXCLUDE:
        cmd += ["--exclude", e]
    try:
        p = subprocess.run(cmd + ["."], cwd=repo, capture_output=True, text=True, timeout=300)
        return json.loads(p.stdout or "{}")
    except Exception:  # noqa: BLE001
        return None


def _line(repo: Path, path: str, n: int) -> str:
    """Texte de la ligne (Semgrep sans compte renvoie « requires login ») : sert d'empreinte stable."""
    try:
        return (repo / path).read_text(errors="replace").splitlines()[n - 1].strip()[:160]
    except Exception:  # noqa: BLE001
        return f"ligne {n}"


def semgrep(repo: Path) -> dict | None:
    """{findings: [...], configs: [...]} ou None si Semgrep n'est pas installé."""
    if not _semgrep_bin():
        return None
    configs = _configs()
    data = _run_semgrep(repo, configs)
    if (data is None or (not data.get("results") and data.get("errors"))) and len(configs) > 1:
        configs = configs[:1]  # registre injoignable : règles embarquées seules
        data = _run_semgrep(repo, configs)
    if data is None:
        return None
    seen, out = set(), []
    for r in data.get("results", []):
        rule = r.get("check_id", "").split(".")[-1] if "app-improver" in r.get("check_id", "") else r.get("check_id", "")
        ex = r.get("extra") or {}
        line = _line(repo, r.get("path", ""), (r.get("start") or {}).get("line", 0))
        key = f"{rule}|{r.get('path')}|{line}"
        if key in seen:
            continue
        seen.add(key)
        out.append({"key": key, "rule": rule, "path": r.get("path", ""), "line": (r.get("start") or {}).get("line", 0),
                    "severity": SEV.get(ex.get("severity", "INFO"), "basse"),
                    "message": (ex.get("message") or "").strip().split("\n")[0][:220], "code": line,
                    "secret": any(w in r.get("check_id", "").lower() for w in ("secret", "credential", "api-key", "token-in"))})
    order = {"haute": 0, "moyenne": 1, "basse": 2}
    out.sort(key=lambda f: (order[f["severity"]], f["path"], f["line"]))
    return {"findings": out, "configs": [Path(c).name if os.sep in c else c for c in configs]}


def knip(repo: Path) -> dict | None:
    """{files, dependencies, devDependencies, exports} inutilisés, ou None (pas de projet JS, ou désactivé)."""
    pkg = repo / "package.json"
    if not pkg.exists() or os.environ.get("APP_IMPROVER_KNIP", "1" if os.environ.get("GITHUB_ACTIONS") == "true" else "0") != "1":
        return None
    if not (repo / "node_modules").exists() or not shutil.which("npx"):
        return None
    try:
        p = subprocess.run(["npx", "--yes", "knip@5", "--reporter", "json", "--no-exit-code", "--no-progress"],
                           cwd=repo, capture_output=True, text=True, timeout=240)
        return parse_knip(p.stdout)
    except Exception:  # noqa: BLE001
        return None


def parse_knip(stdout: str) -> dict | None:
    try:
        data = json.loads(stdout[stdout.index("{"):]) if "{" in stdout else None
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    res = {"files": list(data.get("files") or []), "dependencies": [], "devDependencies": [], "exports": []}
    for issue in data.get("issues") or []:
        f = issue.get("file", "")
        for k in ("dependencies", "devDependencies"):
            res[k] += [d.get("name", "") for d in issue.get(k) or []]
        res["exports"] += [f"{f}:{e.get('name', '')}" for e in (issue.get("exports") or []) + (issue.get("types") or [])]
        if issue.get("files") and f not in res["files"]:
            res["files"].append(f)
    return res


def code_scan(repo: Path, history: bool = False) -> dict:
    res = {"semgrep": semgrep(repo), "knip": knip(repo)}
    if history:
        res["history"] = history_secrets(repo)
    return res


def gate(before: dict | None, after: dict | None) -> list[str]:
    """Bloque une PR qui introduit une faille (haute ou moyenne) ou un secret, selon Semgrep."""
    sb, sa = (before or {}).get("semgrep"), (after or {}).get("semgrep")
    if not sb or not sa:
        return []
    old = {f["key"] for f in sb["findings"]}
    new = [f for f in sa["findings"] if f["key"] not in old and (f["severity"] != "basse" or f["secret"])]
    return [f"code : nouvelle alerte Semgrep {f['rule']} ({f['severity']}) dans {f['path']}:{f['line']} : {f['message']}"
            for f in new[:6]]


def describe(scan: dict | None, limit: int = 12) -> str:
    if not scan or not (scan.get("semgrep") or scan.get("knip") or scan.get("history")):
        return ""
    lines = ["Analyse du code (Semgrep, Knip ; sans IA) :"]
    s = scan.get("semgrep")
    if s:
        fs = s["findings"]
        lines.append(f"- Semgrep ({', '.join(s['configs'])}) : {len(fs)} alerte(s)"
                     + (f", dont {sum(f['severity'] == 'haute' for f in fs)} haute(s)" if fs else ""))
        for f in fs[:limit]:
            lines.append(f"  - [{f['severity']}] {f['path']}:{f['line']} {f['rule']} : {f['message']}")
        if any(f["secret"] for f in fs):
            lines.append("  Un secret dans le code doit être retiré ET révoqué : déplace-le dans une variable "
                         "d'environnement et signale dans follow_ups qu'il faut le régénérer (il reste dans l'historique git).")
    old = [h for h in scan.get("history") or [] if not h["still_present"]]
    if old:
        lines.append(f"- Historique git : {len(old)} secret(s) supprimé(s) du code mais toujours lisibles dans "
                     f"l'historique (ex. {old[0]['path']}, commit {old[0]['commit']}). Les retirer du code ne suffit "
                     "pas : chacun doit être RÉVOQUÉ et régénéré chez son fournisseur. Ne réécris pas l'historique "
                     "toi-même ; mets la révocation en tête de follow_ups (priorité haute).")
    k = scan.get("knip")
    if k and any(k.values()):
        for key, label in (("files", "fichiers jamais importés"), ("dependencies", "dépendances inutilisées"),
                           ("exports", "exports inutilisés")):
            if k[key]:
                lines.append(f"- Knip, {label} ({len(k[key])}) : {', '.join(k[key][:8])}")
        lines.append("  Retirer une dépendance inutilisée allège l'installation et parfois le bundle ; vérifie "
                     "avec les tests et le build. Un fichier « jamais importé » peut être chargé dynamiquement : "
                     "cherche son nom avant de le supprimer.")
    lines.append("Corrige les alertes hautes et moyennes qui sont de vrais problèmes (une alerte sur une valeur "
                 "constante ou déjà assainie est un faux positif : ignore-la). Ne crée jamais de nouvelle alerte : "
                 "le garde-fou refusera la PR.")
    return "\n".join(lines)


def counts(scan: dict | None) -> dict:
    s = (scan or {}).get("semgrep") or {"findings": []}
    k = (scan or {}).get("knip") or {}
    return {"haute": sum(f["severity"] == "haute" for f in s["findings"]),
            "moyenne": sum(f["severity"] == "moyenne" for f in s["findings"]),
            "secrets": sum(f["secret"] for f in s["findings"]),
            "inutilise": len(k.get("files", [])) + len(k.get("dependencies", []))}


def render_line(before: dict | None, after: dict | None) -> str:
    if not before or not before.get("semgrep"):
        return ""
    b, a = counts(before), counts(after) if after else None

    def f(c):
        return f"{c['haute']} haute(s), {c['moyenne']} moyenne(s), {c['secrets']} secret(s)" if c else "–"
    line = f"- Alertes de code Semgrep : {f(b)} → {f(a)}"
    old = [h for h in before.get("history") or [] if not h["still_present"]]
    if old:
        line += f"\n- ⚠️ {len(old)} secret(s) encore lisibles dans l'historique git : à révoquer (voir le rapport)"
    if before.get("knip"):
        line += f"\n- Code mort (Knip, fichiers + dépendances) : {b['inutilise']} → {a['inutilise'] if a else '–'}"
    return line


def history_secrets(repo: Path, max_commits: int = 1000) -> list[dict] | None:
    """Secrets présents dans l'historique git (même supprimés depuis) : Gitleaks s'il est installé,
    sinon recherche intégrée sur les lignes ajoutées par chaque commit. Chaque secret trouvé doit être révoqué."""
    if not (repo / ".git").exists():
        return None
    if shutil.which("gitleaks"):
        try:
            p = subprocess.run(["gitleaks", "git", "--no-banner", "--redact", "--report-format", "json",
                                "--report-path", "-", "--log-opts", f"-n {max_commits}", "."],
                               cwd=repo, capture_output=True, text=True, timeout=300)
            data = json.loads(p.stdout or "[]")
            return [{"commit": d.get("Commit", "")[:8], "path": d.get("File", ""), "rule": d.get("RuleID", ""),
                     "still_present": (repo / d.get("File", "")).exists() and d.get("Secret", "x") in
                     (repo / d.get("File", "")).read_text(errors="replace")} for d in data][:30]
        except Exception:  # noqa: BLE001
            pass
    from .exposure import SECRET_RE
    cred = re.compile(r"""(?i)(api_?key|secret|password|passwd|access_?token|private_?key)\w*["']?\s*[:=]\s*["']([^\s"']{12,})["']""")
    try:
        p = subprocess.run(["git", "log", "-p", "--no-color", "-U0", f"-n{max_commits}", "--format=@@commit %H"],
                           cwd=repo, capture_output=True, text=True, timeout=180, errors="replace")
    except Exception:  # noqa: BLE001
        return None
    out, seen, commit, path = [], set(), "", ""
    for line in p.stdout.splitlines():
        if line.startswith("@@commit "):
            commit = line[9:17]
        elif line.startswith("+++ b/"):
            path = line[6:]
        elif line.startswith("+") and not line.startswith("+++"):
            m = SECRET_RE.search(line) or cred.search(line)
            if m and not re.search(r"(?i)example|exemple|placeholder|xxxx|your_|changeme|\$\{|process\.env|import\.meta", line):
                secret = m.group(m.lastindex or 0)
                if secret in seen:
                    continue
                seen.add(secret)
                cur = repo / path
                present = cur.exists() and secret in cur.read_text(errors="replace")
                out.append({"commit": commit, "path": path, "rule": "cle-connue" if SECRET_RE.search(line) else "identifiant",
                            "still_present": present})
    return out[:30]
