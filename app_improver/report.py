"""Bilan avant/après lisible par un client ou un responsable non technique (HTML autonome, imprimable).

Le corps de PR est fait pour un développeur ; ce bilan dit la même chose en mots simples : ce qui est plus
rapide, plus accessible, mieux référencé, et ce qui a été fait. Aucun chiffre n'y est inventé : tout
vient des mesures indépendantes (Lighthouse, contrôle SEO, chronométrage des clics, axe-core).
"""
from __future__ import annotations

import datetime as dt
import html
import statistics


def _avg(pages: dict, key: str) -> float | None:
    vals = [p.get("scores", {}).get(key) for p in pages.values() if p.get("scores", {}).get(key) is not None]
    return round(statistics.mean(vals)) if vals else None


def _sec(v) -> str:
    try:
        return f"{float(v) / 1000:.1f} s"
    except (TypeError, ValueError):
        return "–"


def _delta(b, a, higher_is_better=True) -> str:
    if b is None or a is None:
        return ""
    better = a > b if higher_is_better else a < b
    if a == b:
        return '<span class="eq">=</span>'
    return f'<span class="{"up" if better else "down"}">{"▲" if better else "▼"}</span>'


def _visual(r) -> str:
    vd = getattr(r, "visual_diff", None)
    if not vd:
        return ""
    from .visual import thumbnails_html
    return thumbnails_html(vd)


AREAS = {"performance": "Vitesse", "interface": "Interface", "accessibilite": "Accessibilité", "fonctionnalite": "Fonctions"}


def _done_or_plan(r, mode: str, done: str) -> str:
    """Après une amélioration : ce qui a été fait. Après un audit : le plan, par gravité, en mots simples."""
    if mode not in ("audit", "verify"):
        return f"<h2>Ce qui a été fait</h2><ul>{done}</ul>"
    e = html.escape
    fs = r.report.get("findings") or []
    if not fs:
        return "<h2>Constats</h2><p>Rien d'important à signaler.</p>"
    order = {"haute": 0, "moyenne": 1, "basse": 2}
    label = {"haute": "À traiter en premier", "moyenne": "Ensuite", "basse": "Quand il y aura le temps"}
    out = ["<h2>Ce qu'il faudrait faire</h2>"]
    for sev in ("haute", "moyenne", "basse"):
        items = [f for f in fs if f.get("severity") == sev]
        if items:
            out.append(f"<h3>{label[sev]} ({len(items)})</h3><ol>" + "".join(
                f"<li><b>{e(AREAS.get(f.get('area'), f.get('area', '')))}</b> : {e(f.get('problem', ''))}"
                f"<br><span class=\"sub\">Correctif proposé : {e(f.get('fix', ''))}</span></li>" for f in items) + "</ol>")
    return "".join(out)


def _facts(r) -> str:
    fc = getattr(r, "factcheck", None)
    if not fc:
        return ""
    n_ok, n_bad = len(fc["claims_ok"]), len(fc["claims_bad"]) + len(fc["refs_bad"])
    if not n_ok and not n_bad:
        return ""
    if not n_bad:
        return f"<p>🔎 Chiffres annoncés vérifiés par une mesure indépendante : {n_ok} sur {n_ok}.</p>"
    return (f"<p>🔎 {n_bad} affirmation(s) non confirmée(s) par la mesure indépendante : "
            + "; ".join(html.escape(x) for x in (fc["claims_bad"] + fc["refs_bad"])[:4]) + "</p>")


def render(r, app_name: str, mode: str) -> str:
    e = html.escape
    rows, bullets = [], []
    pb, pa = _avg(r.baseline, "performance"), _avg(r.final, "performance") if r.final else None
    ab, aa = _avg(r.baseline, "accessibility"), _avg(r.final, "accessibility") if r.final else None
    if pb is not None and pa is not None:
        bullets.append(f"<b>Vitesse</b> : note moyenne {pb}/100 → <b>{pa}/100</b>.")
    if ab is not None and aa is not None:
        bullets.append(f"<b>Accessibilité</b> (personnes handicapées, clavier, contrastes) : {ab}/100 → <b>{aa}/100</b>.")
    if r.seo_before and r.seo_after:
        cb, ca = r.seo_before["counts"], r.seo_after["counts"]
        nb, na = cb.get("haute", 0) + cb.get("moyenne", 0), ca.get("haute", 0) + ca.get("moyenne", 0)
        bullets.append(f"<b>Référencement Google</b> : {nb} problème(s) important(s) ou moyen(s) → <b>{na}</b>.")
    if r.inp_before and r.inp_after and r.inp_before.get("inp_ms") and r.inp_after.get("inp_ms"):
        bullets.append(f"<b>Réactivité</b> : l'action la plus lente répond en {r.inp_before['inp_ms']} ms → "
                       f"<b>{r.inp_after['inp_ms']} ms</b> (bon en dessous de 200 ms).")
    ub, ua = getattr(r, "ux_before", None), getattr(r, "ux_after", None)
    if ub and ua:
        from .ux import issues
        hb = [i for i in issues(ub) if i["severity"] != "basse"]
        ha = [i for i in issues(ua) if i["severity"] != "basse"]
        fb, fa = sum(i["code"].startswith("fn_") for i in hb), sum(i["code"].startswith("fn_") for i in ha)
        bullets.append(f"<b>Interface et fonctions</b> : {len(hb)} défaut(s) visibles ou fonctions cassées → <b>{len(ha)}</b> "
                       f"(dont fonctions qui ne marchent pas : {fb} → {fa}).")
    if r.slow_before and r.slow_after:
        bullets.append(f"<b>Sur un téléphone lent en 3G</b> : la page principale s'affiche en {r.slow_before['LCP_s']} s → "
                       f"<b>{r.slow_after['LCP_s']} s</b>.")
    for page, b in r.baseline.items():
        a = r.final.get(page, {}) if r.final else {}
        sb, sa = b.get("scores", {}), a.get("scores", {})
        nb, na = b.get("numeric", {}), a.get("numeric", {})
        rows.append(f"<tr><td><code>{e(page)}</code></td>"
                    f"<td>{sb.get('performance', '–')} → {sa.get('performance', '–')} {_delta(sb.get('performance'), sa.get('performance'))}</td>"
                    f"<td>{_sec(nb.get('LCP'))} → {_sec(na.get('LCP'))} {_delta(nb.get('LCP'), na.get('LCP'), False)}</td>"
                    f"<td>{sb.get('accessibility', '–')} → {sa.get('accessibility', '–')} {_delta(sb.get('accessibility'), sa.get('accessibility'))}</td>"
                    f"<td>{sb.get('seo', '–')} → {sa.get('seo', '–')} {_delta(sb.get('seo'), sa.get('seo'))}</td></tr>")
    if mode in ("audit", "verify"):
        # Un audit ne change rien : on montre l'état actuel, pas un « avant → après » identique (89 → 89).
        bullets, rows = [], []
        fs = r.report.get("findings") or []
        n = {k: sum(f.get("severity") == k for f in fs) for k in ("haute", "moyenne", "basse")}
        bullets.append(f"<b>{len(fs)} point(s) relevé(s)</b> : {n['haute']} à traiter en premier, {n['moyenne']} ensuite, "
                       f"{n['basse']} mineur(s). Le plan est plus bas.")
        if pb is not None:
            bullets.append(f"<b>Vitesse</b> : note moyenne {pb}/100 sur mobile.")
        if ab is not None:
            bullets.append(f"<b>Accessibilité</b> (personnes handicapées, clavier, contrastes) : {ab}/100.")
        if r.seo_before:
            c = r.seo_before["counts"]
            bullets.append(f"<b>Référencement Google</b> : {c.get('haute', 0) + c.get('moyenne', 0)} problème(s) important(s) ou moyen(s).")
        if ub:
            from .ux import issues
            hb = [i for i in issues(ub) if i["severity"] != "basse"]
            bullets.append(f"<b>Interface et fonctions</b> : {len(hb)} défaut(s) visibles ou fonctions cassées.")
        if r.slow_before:
            bullets.append(f"<b>Sur un téléphone lent en 3G</b> : la page principale s'affiche en {r.slow_before['LCP_s']} s.")
        for page, b in r.baseline.items():
            sb, nb = b.get("scores", {}), b.get("numeric", {})
            rows.append(f"<tr><td><code>{e(page)}</code></td><td>{sb.get('performance', '–')}</td><td>{_sec(nb.get('LCP'))}</td>"
                        f"<td>{sb.get('accessibility', '–')}</td><td>{sb.get('seo', '–')}</td></tr>")
    clicks = ""
    if r.inp_before:
        after = {s["step"]: s for s in (r.inp_after or {}).get("steps", [])}
        trs = "".join(f"<tr><td>{e(s['step'])}</td><td>{s['ms'] if s['ms'] is not None else '–'} ms → "
                      f"{after.get(s['step'], {}).get('ms', '–')} ms</td></tr>" for s in r.inp_before["steps"])
        clicks = f"<h2>Temps de réponse des actions</h2><table><tr><th>Action</th><th>Avant → après</th></tr>{trs}</table>"
    done = "".join(f"<li>{e(c['message'])}</li>" for c in r.commits) or "<li>Aucun changement retenu.</li>"
    sec = ""
    if r.security_before and r.security_before.get("npm"):
        n = (r.security_after or r.security_before)["npm"]
        sec = (f"<h2>Sécurité de base</h2><p>Failles connues dans les bibliothèques utilisées : "
               f"{n['critical']} critique(s), {n['high']} importante(s).</p>")
    watch = [*r.regressions, *(r.report.get("follow_ups") or [])]
    watch_html = ("<h2>Points à surveiller</h2><ul>" + "".join(f"<li>{e(w)}</li>" for w in watch[:8]) + "</ul>") if watch else ""
    ok = all(r.checks.values()) if r.checks else True
    return f"""<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Bilan d'amélioration – {e(app_name)}</title>
<style>
body{{font:16px/1.5 system-ui,sans-serif;max-width:860px;margin:2rem auto;padding:0 1rem;color:#1d2433}}
h1{{font-size:1.6rem;margin-bottom:.2rem}} h2{{font-size:1.15rem;margin-top:2rem;border-bottom:1px solid #e3e6ec;padding-bottom:.3rem}}
.sub{{color:#5b6475}} .box{{background:#f4f7fb;border-radius:10px;padding:1rem 1.25rem}} .box li{{margin:.35rem 0}}
table{{border-collapse:collapse;width:100%;font-size:.95rem}} th,td{{text-align:left;padding:.45rem .5rem;border-bottom:1px solid #e3e6ec}}
.up{{color:#137333}} .down{{color:#b3261e}} .eq{{color:#5b6475}} code{{font-size:.9em}}
.note{{font-size:.85rem;color:#5b6475;margin-top:2rem}} @media print{{body{{margin:0}}}}
</style></head><body>
<h1>{'Audit' if mode in ('audit', 'verify') else "Bilan d'amélioration"} : {e(app_name)}</h1>
<p class="sub">{dt.date.today().strftime('%d/%m/%Y')} · {'état actuel, mesures indépendantes sur mobile' if mode in ('audit', 'verify') else 'mesures indépendantes avant et après les changements, sur mobile'}</p>
<div class="box"><b>En bref</b><ul>{''.join(f'<li>{b}</li>' for b in bullets) or '<li>Pas de mesure comparable.</li>'}</ul>
{_facts(r)}<p>{'✅ Toutes les vérifications automatiques passent.' if ok and not r.regressions else '⚠️ Certaines vérifications demandent une relecture (voir plus bas).'}</p></div>
<h2>Page par page</h2>
<table><tr><th>Page</th><th>Vitesse /100</th><th>Affichage principal</th><th>Accessibilité /100</th><th>Référencement /100</th></tr>{''.join(rows)}</table>
{clicks}
{_done_or_plan(r, mode, done)}
{sec}{_visual(r)}{watch_html}
<p class="note">Notes Lighthouse sur 100 (outil de Google) en simulation mobile ; « affichage principal » = temps avant
que le plus gros élément de la page soit visible (bon : moins de 2,5 s). Les gains réels se confirment chez les
visiteurs dans les 4 semaines suivant la mise en ligne (commande <code>app-improver suivi</code>).
Généré par App Improver ({e(mode)}).</p>
</body></html>"""
