"""Vérification des affirmations du rapport par le code, sans IA.

Un agent peut se tromper de bonne foi : citer un fichier qui n'existe pas, une ligne au-delà de la fin du
fichier, annoncer « LCP 4,1 s → 2,3 s » alors que la contre-mesure dit 3,2 s, ou lister un fichier modifié
qui n'est pas dans le diff. Chaque affirmation vérifiable est confrontée aux mesures indépendantes et au
dépôt ; ce qui ne tient pas est signalé dans la PR et le bilan, à côté de l'affirmation.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

NUM = r"(\d+(?:[.,]\d+)?)"
CLAIM = re.compile(
    r"\b(LCP|FCP|TBT|CLS|performance|perf|accessibilit[ée]|SEO|bonnes pratiques|best-practices)\b"
    r"[^\d→\n]{0,30}?" + NUM + r"\s*(ms|s)?\s*(?:→|->|=>|à)\s*" + NUM + r"\s*(ms|s)?", re.I)
SCORE_KEYS = {"performance": "performance", "perf": "performance", "accessibilite": "accessibility",
              "accessibilité": "accessibility", "seo": "seo", "bonnes pratiques": "best-practices",
              "best-practices": "best-practices"}
REF = re.compile(r"(?<![\w/.:-])((?:[\w@.-]+/)*[\w@.-]+\.(?:jsx?|tsx?|mjs|vue|svelte|astro|css|scss|html|py|json))"
                 r"(?::(\d+))?(?![\w/])")


def _num(x: str) -> float:
    return float(x.replace(",", "."))


def _ms(v: float, unit: str | None, metric: str) -> float:
    if metric == "CLS":
        return v
    if unit == "ms":
        return v
    if unit == "s":
        return v * 1000
    return v * 1000 if v < 60 else v  # « 2,3 → 1,1 » sans unité : des secondes pour LCP/FCP


def _measured(final: dict, metric: str) -> list[float]:
    out = []
    for page in (final or {}).values():
        raw = (page.get("metrics") or {}).get(metric)
        num = (page.get("numeric") or {}).get(metric)
        if isinstance(num, (int, float)):
            out.append(float(num))
        elif isinstance(raw, str):
            m = re.match(r"\s*([\d.,]+)\s*(ms|s)?", raw.replace(" ", " "))
            if m:
                out.append(_ms(_num(m.group(1)), m.group(2), metric))
    return out


def check_claims(texts: list[str], final: dict) -> tuple[list[str], list[str]]:
    """(confirmées, non confirmées) pour les affirmations chiffrées « métrique avant → après »."""
    ok, bad = [], []
    for t in texts:
        for m in CLAIM.finditer(t or ""):
            name, unit_a, after, unit_b = m.group(1), m.group(3), _num(m.group(4)), m.group(5)
            key = name.lower()
            claim = m.group(0).strip()
            if key in SCORE_KEYS and max(_num(m.group(2)), after) < 20:
                continue  # « SEO : 5 → 4 » compte des problèmes, ce n'est pas un score sur 100
            if key in SCORE_KEYS:
                got = [p.get("scores", {}).get(SCORE_KEYS[key]) for p in (final or {}).values()]
                got = [g for g in got if isinstance(g, (int, float))]
                if not got:
                    continue
                (ok if any(abs(g - after) <= 3 for g in got) else bad).append(
                    claim if any(abs(g - after) <= 3 for g in got) else f"{claim} (contre-mesure : {', '.join(map(str, got))})")
                continue
            metric = name.upper()
            got = _measured(final, metric)
            if not got:
                continue
            a = _ms(after, unit_b or unit_a, metric)
            tol = 0.03 if metric == "CLS" else max(0.2 * a, 200 if metric in ("LCP", "FCP") else 50)
            if any(abs(g - a) <= tol for g in got):
                ok.append(claim)
            else:
                shown = [f"{g:.3f}" if metric == "CLS" else (f"{g / 1000:.1f} s" if metric in ("LCP", "FCP") else f"{g:.0f} ms")
                         for g in got]
                bad.append(f"{claim} (contre-mesure : {', '.join(shown)})")
    return ok, bad


def _exists(repo: Path, path: str, sha: str) -> int | None:
    """Nombre de lignes du fichier dans l'arbre actuel ou au départ, None s'il n'existe nulle part."""
    p = repo / path
    if p.is_file():
        return len(p.read_text(errors="replace").splitlines())
    if sha:
        r = subprocess.run(["git", "show", f"{sha}:{path}"], cwd=repo, capture_output=True, text=True, errors="replace")
        if r.returncode == 0:
            return len(r.stdout.splitlines())
    return None


def _referenced(repo: Path, path: str, sha: str = "") -> bool:
    """Le code de l'appli mentionne-t-il ce chemin ? Citer un fichier absent que le code appelle, c'est
    décrire le bug (lien mort, requête en 404), pas inventer une référence."""
    name = path.rsplit("/", 1)[-1]
    for ref in ([sha] if sha else []) + [None]:
        r = subprocess.run(["git", "grep", "-l", "-F", name] + ([ref] if ref else []), cwd=repo, capture_output=True, text=True)
        if r.stdout.strip():
            return True
    return False


def _resolve(repo: Path, path: str) -> str | None:
    """Accepte un chemin partiel (« Card.tsx ») s'il désigne un seul fichier suivi par git, ou un fichier
    produit par la mesure (rapports Lighthouse, captures dans .app-improver)."""
    if (repo / path).exists():
        return path
    out = repo / ".app-improver"
    if out.is_dir():
        hit = next((p for p in out.rglob(path.rsplit("/", 1)[-1])), None)
        if hit:
            return str(hit.relative_to(repo))
    r = subprocess.run(["git", "ls-files", f"*{path}"], cwd=repo, capture_output=True, text=True)
    hits = [h for h in r.stdout.splitlines() if h.endswith("/" + path) or h == path]
    return hits[0] if len(hits) == 1 else None


def check_refs(repo: Path, report: dict, start_sha: str = "") -> list[str]:
    bad = []
    seen = set()
    for f in report.get("findings", []):
        for field in ("evidence", "problem", "fix"):
            for m in REF.finditer(f.get(field) or ""):
                path, line = m.group(1), m.group(2)
                if path.startswith(("http", "node_modules")) or "://" in path or (path, line) in seen:
                    continue
                seen.add((path, line))
                real = _resolve(repo, path)
                n = _exists(repo, real, start_sha) if real else None
                if n is None and (field == "fix" or (real is None and _referenced(repo, path, start_sha))):
                    continue  # un correctif peut proposer un fichier à créer ; un fichier appelé mais absent est le bug
                if n is None and not (start_sha and subprocess.run(["git", "cat-file", "-e", f"{start_sha}:{path}"],
                                                                     cwd=repo, capture_output=True).returncode == 0):
                    bad.append(f"fichier cité introuvable : {path}")
                elif line and n is not None and int(line) > n:
                    bad.append(f"ligne citée au-delà de la fin du fichier : {path}:{line} ({n} lignes)")
    return bad


def check_changed_files(repo: Path, report: dict, start_sha: str) -> list[str]:
    if not start_sha:
        return []
    r = subprocess.run(["git", "diff", "--name-only", f"{start_sha}..HEAD"], cwd=repo, capture_output=True, text=True)
    changed = set(r.stdout.split())
    if not changed:
        return []
    bad = []
    for ch in report.get("changes", []):
        for f in ch.get("files", []):
            f = f.strip("`").split(":")[0]
            if f and not any(c == f or c.endswith("/" + f) for c in changed):
                bad.append(f"fichier annoncé comme modifié mais absent du diff : {f}")
    return bad[:8]


def factcheck(repo: Path, report: dict, final: dict, commits: list[dict], start_sha: str = "") -> dict:
    texts = [c.get("impact", "") for c in commits] + [c.get("impact", "") for c in report.get("changes", [])] \
        + [report.get("summary", "")]
    ok, bad = check_claims(texts, final)
    return {"claims_ok": ok, "claims_bad": bad,
            "refs_bad": check_refs(repo, report, start_sha) + check_changed_files(repo, report, start_sha)}


def render(fc: dict | None) -> str:
    if not fc or not (fc["claims_ok"] or fc["claims_bad"] or fc["refs_bad"]):
        return ""
    lines = ["## Vérification des affirmations (par le code, sans IA)\n"]
    lines.append(f"- Chiffres annoncés confirmés par la contre-mesure : {len(fc['claims_ok'])}"
                 f"/{len(fc['claims_ok']) + len(fc['claims_bad'])}")
    lines += [f"- ⚠️ non confirmé : {b}" for b in fc["claims_bad"]]
    lines += [f"- ⚠️ {b}" for b in fc["refs_bad"]]
    if not fc["claims_bad"] and not fc["refs_bad"]:
        lines.append("- Fichiers et lignes cités : tous trouvés dans le dépôt.")
    return "\n".join(lines) + "\n"


def repair_note(fc: dict) -> str:
    """Consigne pour l'agent quand son rapport contient des affirmations fausses."""
    items = fc["claims_bad"] + fc["refs_bad"]
    return ("Ton rapport contient des affirmations que le code n'a pas pu confirmer :\n"
            + "\n".join(f"- {i}" for i in items[:10])
            + "\nCorrige le rapport (StructuredOutput) : reprends les chiffres de la contre-mesure, cite des "
            "fichiers et lignes qui existent, ne liste que les fichiers réellement modifiés. Renvoie le rapport "
            "COMPLET : garde tous les autres constats, changements et suites tels quels, ne retire aucun constat "
            "(corrige seulement sa preuve). Ne change pas le code.")


def accept_fix(original: dict, fixed: dict) -> dict:
    """Prend le rapport corrigé seulement s'il ne perd pas de contenu (un constat ne disparaît pas)."""
    out = dict(original)
    for k in ("findings", "changes"):
        if fixed.get(k) and len(fixed[k]) >= len(original.get(k, [])):
            out[k] = fixed[k]
    if fixed.get("summary") and len(fixed["summary"]) >= 0.6 * len(original.get("summary", "")):
        out["summary"] = fixed["summary"]
    return out
