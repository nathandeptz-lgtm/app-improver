"""Mesures fiables : Lighthouse en médiane de plusieurs passes, données terrain CrUX, et contrôle anti-régression.

Pourquoi : une seule passe Lighthouse varie de ±5 à 10 points ; les agents qui décident sur une
seule mesure « améliorent » souvent du bruit. Et le labo ne dit pas tout : les données terrain
(CrUX, vrais utilisateurs Chrome) servent à choisir quoi corriger en priorité.
"""
from __future__ import annotations

import asyncio
import re
import json
import os
import statistics
import time
import urllib.request
from pathlib import Path

CWV = {
    "first-contentful-paint": "FCP",
    "largest-contentful-paint": "LCP",
    "total-blocking-time": "TBT",
    "cumulative-layout-shift": "CLS",
    "speed-index": "SpeedIndex",
    "interactive": "TTI",
}


def summarize_lighthouse(lhr: dict) -> dict:
    """Réduit un rapport Lighthouse (~1 Mo) à l'essentiel pour l'agent."""
    cats = {k: round((v.get("score") or 0) * 100) for k, v in lhr.get("categories", {}).items()}
    audits = lhr.get("audits", {})
    metrics = {label: audits[k].get("displayValue") for k, label in CWV.items() if k in audits}
    numeric = {label: audits[k].get("numericValue") for k, label in CWV.items() if k in audits}
    opportunities, failing = [], []
    for a in audits.values():
        score = a.get("score")
        if score is None or score >= 0.9 or a["id"] in CWV:
            continue
        details = a.get("details") or {}
        item = {"id": a["id"], "title": a.get("title"), "value": a.get("displayValue")}
        items = details.get("items") or []
        # Certains audits (arbre de dépendances réseau, document.write…) ont des « items » qui ne sont pas
        # une liste : constaté au banc, toute la mesure du site plantait.
        if not isinstance(items, list):
            items = list(items.values()) if isinstance(items, dict) else []
        items = [it for it in items if isinstance(it, dict)]
        # Lighthouse 13 (insights) : détails de type « list » qui contiennent des sous-tableaux.
        if items and all(it.get("type") in ("table", "opportunity", "list", "checklist", "node") for it in items):
            items = [sub for it in items for sub in (it.get("items") or []) if isinstance(sub, dict)] or []
        if items:
            item["examples"] = []
            for it in items[:3]:
                ex = {k: v for k, v in it.items() if k in ("url", "node", "wastedBytes", "wastedMs", "totalBytes")}
                if isinstance(ex.get("node"), dict):
                    ex["node"] = ex["node"].get("snippet") or ex["node"].get("selector")
                item["examples"].append(ex)
        savings = details.get("overallSavingsMs")
        if savings is None and a.get("metricSavings"):  # Lighthouse 13 : gain estimé par métrique
            savings = max((v or 0) for k, v in a["metricSavings"].items() if k in ("LCP", "FCP", "TBT", "INP")) \
                if any(k in ("LCP", "FCP", "TBT", "INP") for k in a["metricSavings"]) else None
        if details.get("type") == "opportunity" or (savings or 0) > 0:
            item["savings_ms"] = savings
            opportunities.append(item)
        else:
            failing.append(item)
    opportunities.sort(key=lambda x: -(x.get("savings_ms") or 0))
    return {
        "scores": cats,
        "metrics": metrics,
        "numeric": numeric,
        "top_opportunities": opportunities[:8],
        "failing_audits": failing[:15],
    }


def _lighthouse_pkg() -> str:
    """Lighthouse 13 (audits « insights », les mêmes que le panneau Performance de Chrome) exige Node ≥ 22.19 ;
    sinon on garde Lighthouse 12. Les scores sont calculés pareil (sur les métriques)."""
    import subprocess
    try:
        v = subprocess.run(["node", "--version"], capture_output=True, text=True, timeout=10).stdout.strip().lstrip("v")
        major, minor = (int(x) for x in v.split(".")[:2])
        return "lighthouse@13" if (major, minor) >= (22, 19) else "lighthouse@12"
    except Exception:  # noqa: BLE001
        return "lighthouse@12"


# Téléphone d'entrée de gamme en 3G lente (profil « Slow 3G » de Chrome, processeur ×6) : là où les gains
# comptent le plus. Lighthouse mobile par défaut simule une 4G lente et un processeur ×4.
SLOW_3G = ["--throttling-method=simulate", "--throttling.rttMs=400", "--throttling.throughputKbps=400",
           "--throttling.cpuSlowdownMultiplier=6"]


async def lighthouse_once(url: str, form_factor: str, out_dir: Path | None, extra: list[str] | None = None) -> dict:
    flags = [
        "npx", "-y", _lighthouse_pkg(), url,
        "--output=json", "--output-path=stdout", "--quiet",
        "--only-categories=performance,accessibility,best-practices,seo",
        "--chrome-flags=--headless=new --no-sandbox --disable-gpu",
    ]
    if form_factor == "desktop":
        flags.append("--preset=desktop")
    flags += extra or []
    from . import auth
    if auth.headers():  # pages privées : Lighthouse envoie le cookie de session
        flags.append("--extra-headers=" + json.dumps(auth.headers()))
    proc = await asyncio.create_subprocess_exec(
        *flags, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=300)
    if proc.returncode != 0:
        raise RuntimeError(stderr.decode()[-2000:])
    if out_dir:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / f"lhr-{form_factor}-{int(time.time() * 1000)}.json").write_bytes(stdout)
    return summarize_lighthouse(json.loads(stdout))


async def lighthouse(url: str, form_factor: str = "mobile", runs: int = 3, out_dir: Path | None = None) -> dict:
    """Lance `runs` passes et garde la passe médiane (sur le score de performance), comme Lighthouse CI."""
    results = [await lighthouse_once(url, form_factor, out_dir) for _ in range(max(1, runs))]
    results.sort(key=lambda r: r["scores"].get("performance", 0))
    median = results[len(results) // 2]
    perf = [r["scores"].get("performance", 0) for r in results]
    median["variance"] = {
        "runs": len(results),
        "performance_scores": perf,
        "spread": max(perf) - min(perf),
    }
    return median


# --- Données terrain (CrUX) -------------------------------------------------------------------

def crux(production_url: str, form_factor: str = "PHONE") -> dict | None:
    """p75 des vrais utilisateurs Chrome sur 28 jours. Nécessite CRUX_API_KEY. None si indisponible."""
    key = os.environ.get("CRUX_API_KEY")
    if not key or not production_url:
        return None
    body = json.dumps({"url": production_url, "formFactor": form_factor}).encode()
    for attempt in ("url", "origin"):
        if attempt == "origin":
            from urllib.parse import urlsplit
            parts = urlsplit(production_url)
            body = json.dumps({"origin": f"{parts.scheme}://{parts.netloc}", "formFactor": form_factor}).encode()
        req = urllib.request.Request(
            f"https://chromeuxreport.googleapis.com/v1/records:queryRecord?key={key}",
            data=body, headers={"Content-Type": "application/json"}, method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                rec = json.load(r).get("record", {})
        except Exception:
            continue  # 404 = pas assez de trafic pour cette URL : on tente l'origine
        out = {"scope": attempt}
        for name, m in rec.get("metrics", {}).items():
            p75 = (m.get("percentiles") or {}).get("p75")
            if p75 is not None:
                out[name] = p75
        return out
    return None


FIELD_THRESHOLDS = {  # seuils « bon » de Google
    "largest_contentful_paint": 2500,
    "interaction_to_next_paint": 200,
    "cumulative_layout_shift": 0.1,
}


def describe_field(field: dict | None) -> str:
    if not field:
        return "Pas de données terrain (CrUX) disponibles : base-toi sur les mesures de labo."
    lines = [f"Données terrain CrUX (p75, 28 jours, mobile, niveau {field['scope']}) :"]
    for name, good in FIELD_THRESHOLDS.items():
        if name in field:
            v = float(field[name])
            lines.append(f"- {name} = {field[name]} ({'bon' if v <= good else 'À AMÉLIORER'}, seuil {good})")
    lines.append("Priorise ce qui est mauvais sur le terrain. INP n'a pas d'équivalent labo : utilise "
                 "TBT et les traces d'interaction comme indices, sans promettre de gain INP.")
    return "\n".join(lines)


async def slow_mobile(base_url: str, page: str) -> dict | None:
    """Temps d'affichage sur téléphone lent en 3G lente (une passe, page principale). None si échec."""
    try:
        r = await lighthouse_once(base_url.rstrip("/") + "/" + page.lstrip("/"), "mobile", None, SLOW_3G)
    except Exception:  # noqa: BLE001
        return None
    n = r.get("numeric", {})
    return {"page": page, "score": r["scores"].get("performance"),
            "FCP_s": round((n.get("FCP") or 0) / 1000, 1), "LCP_s": round((n.get("LCP") or 0) / 1000, 1),
            "TBT_ms": round(n.get("TBT") or 0)}


# --- Contrôle anti-régression ----------------------------------------------------------------

def gate(before: dict, after: dict, budgets: dict, max_score_drop: int) -> list[str]:
    """Compare deux mesures (sorties de `lighthouse`). Renvoie la liste des problèmes bloquants."""
    problems = []
    for cat, b in before.get("scores", {}).items():
        a = after.get("scores", {}).get(cat)
        if a is not None and a < b - max_score_drop:
            problems.append(f"score {cat} en baisse : {b} → {a}")
    num = after.get("numeric", {})
    # Les scores plafonnent (un score de 25 ne peut plus beaucoup baisser) : on regarde aussi les
    # métriques brutes. Régression = +20 % ET au-delà d'un seuil absolu, pour ignorer le bruit.
    floors = {"LCP": 500, "TBT": 100, "FCP": 300, "CLS": 0.05}
    for metric, floor in floors.items():
        b, a = before.get("numeric", {}).get(metric), num.get(metric)
        if b is not None and a is not None and a > b * 1.2 and a - b > floor:
            fmt = (lambda v: f"{v:.3f}") if metric == "CLS" else (lambda v: f"{round(v)} ms")
            problems.append(f"{metric} en hausse : {fmt(b)} → {fmt(a)}")
    limits = {
        "performance": ("scores", "performance", "min"),
        "accessibility": ("scores", "accessibility", "min"),
        "lcp_ms": ("numeric", "LCP", "max"),
        "tbt_ms": ("numeric", "TBT", "max"),
        "cls": ("numeric", "CLS", "max"),
    }
    for key, limit in budgets.items():
        if key not in limits:
            continue
        section, metric, kind = limits[key]
        val = (after.get("scores", {}) if section == "scores" else num).get(metric)
        if val is None:
            continue
        # Un budget n'est bloquant que si on était dans le budget avant (on ne bloque pas un existant).
        prev = (before.get("scores", {}) if section == "scores" else before.get("numeric", {})).get(metric)
        broke = (val < limit) if kind == "min" else (val > limit)
        was_ok = prev is None or ((prev >= limit) if kind == "min" else (prev <= limit))
        if broke and was_ok:
            problems.append(f"budget {key} dépassé : {round(val, 3)} (limite {limit})")
    return problems


def median_of(values: list[float]) -> float:
    return statistics.median(values) if values else 0.0


# --- Poids du build (idée de size-limit / bundlewatch) -------------------------------------------

def bundle_stats(dist: Path) -> dict | None:
    """Poids gzip du JS et du CSS produits par le build. None si pas de dossier de build."""
    import gzip
    if not dist.is_dir():
        return None
    js = css = 0
    files = []
    for f in dist.rglob("*"):
        if f.suffix not in (".js", ".mjs", ".css") or not f.is_file() or ".map" in f.name:
            continue
        size = len(gzip.compress(f.read_bytes(), 6))
        if f.suffix == ".css":
            css += size
        else:
            js += size
        files.append((f.relative_to(dist).as_posix(), size))
    files.sort(key=lambda x: -x[1])
    return {
        "js_kb": round(js / 1024, 1),
        "css_kb": round(css / 1024, 1),
        "largest": [{"file": n, "gzip_kb": round(s / 1024, 1)} for n, s in files[:8]],
    }


def bundle_gate(before: dict | None, after: dict | None, budgets: dict, tolerance_kb: float = 2.0) -> list[str]:
    """Bloque une hausse du poids JS/CSS au-delà de max(2 Ko, 3 %) gzip : un correctif nécessaire de
    quelques lignes (ex. service worker de 1 Ko sur une appli de 1 Ko, banc « agenda ») n'est pas une régression."""
    if not before or not after:
        return []
    problems = []
    for key in ("js_kb", "css_kb"):
        if after[key] > before[key] + max(tolerance_kb, before[key] * 0.03):
            problems.append(f"{key.split('_')[0].upper()} plus lourd : {before[key]} → {after[key]} Ko gzip")
    if "js_kb" in budgets and after["js_kb"] > budgets["js_kb"] >= before["js_kb"]:
        problems.append(f"budget js_kb dépassé : {after['js_kb']} Ko (limite {budgets['js_kb']})")
    return problems


# --- Objectif chiffré (idée des boucles d'optimisation vers une cible mesurable) -------------------

def parse_target(spec: str) -> list[tuple[str, str, float]]:
    """'LCP<2500, performance>=90' -> [('LCP','<',2500.0), ('performance','>=',90.0)]"""
    out = []
    for part in filter(None, (p.strip() for p in spec.split(","))):
        m = re.match(r"^([A-Za-z-]+)\s*(<=|>=|<|>)\s*([\d.]+)$", part)
        if not m:
            raise ValueError(f"Objectif illisible : {part!r} (ex. 'LCP<2500, performance>=90')")
        out.append((m.group(1), m.group(2), float(m.group(3))))
    return out


def target_status(target: list[tuple[str, str, float]], pages: dict) -> list[str]:
    """Liste de ce qui n'atteint pas encore l'objectif, toutes pages confondues (vide = atteint)."""
    import operator
    ops = {"<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge}
    missing = []
    for page, m in pages.items():
        for name, op, val in target:
            v = m.get("scores", {}).get(name, m.get("numeric", {}).get(name.upper()))
            if v is not None and not ops[op](v, val):
                missing.append(f"`{page}` : {name} = {round(v, 3)} (objectif {op} {val:g})")
    return missing


# --- Préservation du contenu ------------------------------------------------------------------
# Leçon du banc d'essai : pour gagner des points, un agent peut retirer un script… et la bannière ou
# la fonction qu'il portait. Les scores montent, l'appli perd une fonctionnalité. On compare donc le
# texte visible et les éléments interactifs avant/après.

CONTENT_JS = """
async () => {
  await new Promise(r => setTimeout(r, 1500));  // laisse apparaître les contenus injectés tard
  const lines = document.body.innerText.split('\\n').map(s => s.trim()).filter(s => s.length >= 3);
  const interactive = document.querySelectorAll(
    'a[href], button, input, select, textarea, [onclick], [role=button], [role=link], [tabindex]:not([tabindex="-1"])').length;
  return { lines: [...new Set(lines)].slice(0, 400), interactive };
}
"""


async def content_snapshot(url: str) -> dict | None:
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        return None
    async with async_playwright() as p:
        try:
            browser = await p.chromium.launch()
        except Exception:  # noqa: BLE001
            browser = await p.chromium.launch(channel="chrome")
        try:
            from . import auth
            ctx = await browser.new_context(viewport={"width": 1280, "height": 900}, **auth.context_options())
            pg = await ctx.new_page()
            await pg.goto(url, wait_until="networkidle", timeout=60_000)
            return await pg.evaluate(CONTENT_JS)
        except Exception:  # noqa: BLE001
            return None
        finally:
            await browser.close()


def _fix_mojibake(line: str) -> str:
    # « PubliÃ© », « 49 â‚¬ » : de l'UTF-8 lu comme Windows-1252. Corriger l'encodage est une bonne
    # modification, pas une perte de contenu : on compare donc les deux versions réparées.
    try:
        return line.encode("cp1252").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return line


def _words(line: str) -> set[str]:
    """Mots de 3 lettres ou plus, sans accents ni nombres (dates, totaux, données aléatoires)."""
    import unicodedata
    folded = unicodedata.normalize("NFKD", _fix_mojibake(line).lower())
    folded = "".join(c for c in folded if not unicodedata.combining(c))
    return set(re.findall(r"[a-z]{3,}", folded))


def content_loss(before: dict | None, after: dict | None) -> list[str]:
    """Textes visibles disparus et éléments interactifs perdus. Vide si rien de notable."""
    if not before or not after:
        return []
    # Un texte est « perdu » si la plupart de ses mots n'apparaissent plus nulle part sur la page :
    # un contenu déplacé, découpé, reformaté ou affiché par lots n'est pas une perte.
    after_words: set[str] = set().union(*(_words(x) for x in after["lines"])) if after["lines"] else set()
    lost = []
    for x in before["lines"]:
        w = _words(x)
        if w and len(w - after_words) / len(w) >= 0.7:
            lost.append(_fix_mojibake(x))
    # Un libellé court reformulé (« En savoir plus » → « Découvrir nos services ») est une amélioration,
    # pas une perte, tant que le nombre de liens et de boutons ne baisse pas.
    if after["interactive"] >= before["interactive"]:
        lost = [x for x in lost if len(x.split()) >= 4]
    problems = []
    if lost and (len(lost) / max(1, len(before["lines"])) > 0.15 or len(lost) >= 3):
        shown = "; ".join(f"« {x[:60]} »" for x in lost[:4])
        problems.append(f"{len(lost)} texte(s) visible(s) ont disparu : {shown}")
    if after["interactive"] < before["interactive"]:
        problems.append(f"éléments interactifs : {before['interactive']} → {after['interactive']}")
    return problems
