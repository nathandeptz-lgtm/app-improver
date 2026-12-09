"""Suivi après mise en ligne : la PR a-t-elle accéléré le site chez les vrais visiteurs ?

On compare les données terrain de Chrome (CrUX History API, p75 des vrais utilisateurs Chrome sur 28 jours
glissants, une valeur par semaine) avant la mise en ligne et après. Une fenêtre « après » ne compte que
si ses 28 jours commencent après la mise en ligne : sinon elle mélange l'avant et l'après.
Nécessite CRUX_API_KEY (gratuite, Google Cloud) et un site avec assez de trafic Chrome.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import urllib.parse
import urllib.request

METRICS = {"largest_contentful_paint": ("LCP", "ms", 2500), "interaction_to_next_paint": ("INP", "ms", 200),
           "cumulative_layout_shift": ("CLS", "", 0.1), "first_contentful_paint": ("FCP", "ms", 1800),
           "experimental_time_to_first_byte": ("TTFB", "ms", 800)}


def _day(d: dict) -> dt.date:
    return dt.date(d["year"], d["month"], d["day"])


def history(production_url: str, form_factor: str = "PHONE", key: str | None = None) -> dict | None:
    key = key or os.environ.get("CRUX_API_KEY")
    if not key or not production_url:
        return None
    parts = urllib.parse.urlsplit(production_url)
    for scope, body in (("page", {"url": production_url}), ("site", {"origin": f"{parts.scheme}://{parts.netloc}"})):
        req = urllib.request.Request(
            f"https://chromeuxreport.googleapis.com/v1/records:queryHistoryRecord?key={key}",
            data=json.dumps({**body, "formFactor": form_factor, "collectionPeriodCount": 40,
                             "metrics": list(METRICS)}).encode(),
            headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=30) as r:  # noqa: S310
                rec = json.load(r)["record"]
        except Exception:  # noqa: BLE001 (404 = pas assez de trafic : on tente le site entier)
            continue
        return {"scope": scope, **compare_input(rec)}
    return None


def compare_input(rec: dict) -> dict:
    periods = [(_day(p["firstDate"]), _day(p["lastDate"])) for p in rec.get("collectionPeriods", [])]
    series = {}
    for name, m in rec.get("metrics", {}).items():
        vals = (m.get("percentilesTimeseries") or {}).get("p75s") or []
        series[name] = [None if v in (None, "NaN") else float(v) for v in vals]
    return {"periods": periods, "series": series}


def compare(hist: dict, released: dt.date) -> dict:
    """Moyenne des p75 sur les 4 dernières fenêtres entièrement avant / les fenêtres entièrement après."""
    out = {"scope": hist["scope"], "released": released.isoformat(), "metrics": {}}
    periods = hist["periods"]
    before_idx = [i for i, (_, last) in enumerate(periods) if last < released][-4:]
    after_idx = [i for i, (first, _) in enumerate(periods) if first > released]
    out["after_windows"] = len(after_idx)
    for name, vals in hist["series"].items():
        if name not in METRICS:
            continue
        b = [vals[i] for i in before_idx if i < len(vals) and vals[i] is not None]
        a = [vals[i] for i in after_idx if i < len(vals) and vals[i] is not None]
        if b and a:
            out["metrics"][name] = {"avant": round(sum(b) / len(b), 3), "après": round(sum(a) / len(a), 3)}
    return out


def render(c: dict) -> str:
    label, lines = {"page": "la page", "site": "tout le site"}, []
    lines.append(f"Vrais visiteurs Chrome sur mobile (p75, {label.get(c['scope'], c['scope'])}), mise en ligne le {c['released']} :")
    if not c["after_windows"]:
        return lines[0] + "\nPas encore de fenêtre de 28 jours entièrement après la mise en ligne : revenez dans quelques semaines."
    lines.append("\n| Mesure | Avant | Après | Évolution | Seuil « bon » |\n|---|---|---|---|---|")
    for name, v in c["metrics"].items():
        short, unit, good = METRICS[name]
        b, a = v["avant"], v["après"]
        pct = (a - b) / b * 100 if b else 0
        fmt = (lambda x: f"{x:.2f}") if not unit else (lambda x: f"{round(x)} ms")
        verdict = "mieux" if a < b * 0.97 else "moins bien" if a > b * 1.03 else "stable"
        lines.append(f"| {short} | {fmt(b)} | {fmt(a)} | {pct:+.0f} % ({verdict}) | {fmt(good)} |")
    lines.append(f"\n{c['after_windows']} fenêtre(s) de 28 jours après la mise en ligne. Ces chiffres dépendent aussi "
                 "du trafic et des autres changements du site : c'est une tendance, pas une preuve.")
    return "\n".join(lines)
