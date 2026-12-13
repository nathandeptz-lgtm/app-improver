"""Interface et fonctions : ce que Lighthouse et axe ne voient pas, mesuré sans IA.

Deux contrôles, page par page, en mobile (390 px) et en bureau (1280 px) :

* **Interface** (`ui_audit`) : défilement horizontal, éléments qui débordent de l'écran, textes qui se
  chevauchent ou sont coupés, texte trop petit sur mobile, cibles tactiles trop petites (WCAG 2.5.8),
  lignes trop longues, images cassées ou déformées, et cohérence du système de design (nombre de tailles
  de texte, de polices, de rayons, de couleurs d'accent).
* **Fonctions** (`functional_audit`) : erreurs JavaScript au chargement, requêtes en échec, liens
  internes morts, boutons qui ne font rien ou qui plantent quand on clique, chargements qui ne se
  terminent jamais, formulaires sans bouton d'envoi.

Les études sur la critique d'interface par IA (UICrit, 2024) montrent que l'avis « à l'œil » d'un
modèle seul est souvent faux (13 % de critiques valides sans exemples). On donne donc à l'agent des
constats mesurés, avec l'élément en cause, avant toute retouche visuelle ; la capture d'écran sert à
vérifier, pas à deviner. Le contrôle sert aussi de garde-fou : une PR qui ajoute un défaut est bloquée.
"""
from __future__ import annotations

import asyncio
import re
from urllib.parse import urljoin, urlparse

from . import auth

UI_JS = r"""
([mobile, W]) => {
  const out = {};
  // Visible pour de vrai : checkVisibility() voit aussi le contenu des <details> fermés et content-visibility
  // (cas réel : MargeClair), que getBoundingClientRect seul prend pour visible.
  const cv = el => el.checkVisibility ? el.checkVisibility({contentVisibilityAuto: true, opacityProperty: true, visibilityProperty: true})
                                      : (() => { const s = getComputedStyle(el); return s.display !== 'none' && s.visibility !== 'hidden' && +s.opacity !== 0; })();
  // Masqué à l'écran mais lu par les lecteurs d'écran (sr-only) : rien à juger visuellement.
  const srOnly = el => { for (let e = el; e && e !== document.body; e = e.parentElement) {
      const r = e.getBoundingClientRect(), s = getComputedStyle(e);
      if ((r.width <= 1 || r.height <= 1) && /hidden|clip/.test(s.overflow + s.overflowX)) return true;
      if (/rect\(0(px)?,? 0(px)?,? 0(px)?,? 0(px)?\)/.test(s.clip) || /inset\(50%\)/.test(s.clipPath)) return true; } return false; };
  // Rectangle réellement visible : découpé par les ancêtres qui défilent ou coupent (overflow ≠ visible).
  const clipRect = (el, r) => { let [l, t, rt, b] = [r.left, r.top, r.right, r.bottom];
    for (let e = el.parentElement; e && e !== document.body && e !== document.documentElement; e = e.parentElement) {
      const s = getComputedStyle(e);
      if (s.overflowX !== 'visible' || s.overflowY !== 'visible') { const q = e.getBoundingClientRect();
        if (s.overflowX !== 'visible') { l = Math.max(l, q.left); rt = Math.min(rt, q.right); }
        if (s.overflowY !== 'visible') { t = Math.max(t, q.top); b = Math.min(b, q.bottom); } } }
    return {left: l, top: t, right: rt, bottom: b, width: Math.max(0, rt - l), height: Math.max(0, b - t)}; };
  const vis = el => { if (!cv(el)) return false; const r = el.getBoundingClientRect(); if (!(r.width > 0 && r.height > 0)) return false;
                      return !el.closest('select, option, datalist, template, noscript') && !srOnly(el); };
  const name = el => (el.tagName.toLowerCase() + (el.id ? '#' + el.id : (el.classList[0] ? '.' + el.classList[0] : ''))
                      + ' « ' + (el.innerText || el.getAttribute('aria-label') || el.alt || '').trim().replace(/\s+/g, ' ').slice(0, 30) + ' »');
  const all = [...document.querySelectorAll('body *')].filter(vis);

  out.horizontal_scroll = document.scrollingElement.scrollWidth > W + 1;
  // Éléments qui débordent à droite (on garde le plus haut de chaque branche)
  const over = all.filter(el => { const r = el.getBoundingClientRect(); return r.right > W + 2 && r.width < 4 * W; })
                  .filter(el => !el.closest('[style*="overflow"], pre, code, table, [class*="carousel"], [class*="slider"]') ||
                                getComputedStyle(el.parentElement || el).overflowX === 'visible');
  out.overflowing = over.filter(el => !over.includes(el.parentElement)).slice(0, 5).map(name);

  // Feuilles de texte
  const leaves = all.filter(el => [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim().length > 1)).slice(0, 600);

  // Texte coupé sans ellipse ni moyen de le lire en entier
  out.clipped_text = leaves.filter(el => { const s = getComputedStyle(el);
      return /hidden|clip/.test(s.overflow + s.overflowX + s.overflowY) && s.textOverflow !== 'ellipsis' && !el.title &&
             !s.webkitLineClamp?.match(/^\d/) && (el.scrollWidth > el.clientWidth + 2 || el.scrollHeight > el.clientHeight + 4); })
    .slice(0, 5).map(name);

  // Textes qui se chevauchent : on compare ligne par ligne (getClientRects, pour les liens sur plusieurs
  // lignes), chaque rectangle découpé par ses ancêtres qui défilent ; recouvrement > 30 % de la plus petite.
  const pinned = el => { for (let e = el; e && e !== document.body; e = e.parentElement)
      if (/fixed|sticky/.test(getComputedStyle(e).position)) return true; return false; };
  const boxesOf = el => [...el.getClientRects()].map(r => clipRect(el, r)).filter(r => r.width > 1 && r.height > 1 && r.top < 4000);
  const rects = leaves.map(el => [el, boxesOf(el)]).filter(([, bs]) => bs.length);
  const overlaps = [];
  for (let i = 0; i < rects.length && overlaps.length < 5; i++) for (let j = i + 1; j < rects.length && overlaps.length < 5; j++) {
    const [a, ba] = rects[i], [b, bb] = rects[j];
    if (a.contains(b) || b.contains(a)) continue;
    if (pinned(a) || pinned(b)) continue;  // barre fixe ou collante (ou son contenu) : recouvre par conception
    const hit = ba.some(ra => bb.some(rb => { const x = Math.min(ra.right, rb.right) - Math.max(ra.left, rb.left),
      y = Math.min(ra.bottom, rb.bottom) - Math.max(ra.top, rb.top);
      return x > 2 && y > 2 && x * y > 0.3 * Math.min(ra.width * ra.height, rb.width * rb.height); }));
    if (hit) overlaps.push(name(a) + ' ↔ ' + name(b));
  }
  out.overlapping_text = overlaps;

  // Texte trop petit sur mobile
  out.small_text = mobile ? leaves.filter(el => parseFloat(getComputedStyle(el).fontSize) < 12 && !el.closest('sup,sub,small,footer,[role=contentinfo]') &&
                                  (el.innerText || '').trim().length > 4)  // badges, unités, compteurs : courts et voulus
                                  .slice(0, 5).map(name) : [];

  // Cibles tactiles (WCAG 2.5.8 : 24×24 px, ou 24 px d'espace autour ; on vérifie la taille seule, hors liens dans le texte)
  const targets = all.filter(el => el.matches('a[href],button,input:not([type=hidden]),select,textarea,[role=button],[role=link],[role=tab],[role=checkbox]') &&
                                    !el.closest('[disabled],[aria-disabled="true"]'));
  const inline = el => el.tagName === 'A' && getComputedStyle(el).display === 'inline' && (el.parentElement?.innerText || '').length > (el.innerText || '').length + 20;
  // Exception d'espacement de 2.5.8 : une petite cible passe si un cercle de 24 px centré sur elle ne touche aucune autre cible.
  const boxes = targets.map(el => [el, el.getBoundingClientRect()]);
  const near = (el, r) => { const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
    // voisin mesuré ligne par ligne (getClientRects) : un lien sur 3 lignes n'occupe pas son rectangle englobant
    return boxes.some(([o]) => o !== el && !o.contains(el) && !el.contains(o) && [...o.getClientRects()].some(q =>
      Math.hypot(Math.max(q.left - cx, 0, cx - q.right), Math.max(q.top - cy, 0, cy - q.bottom)) < 12)); };
  out.small_targets = targets.filter(el => { if ((el.type === 'checkbox' || el.type === 'radio') && el.labels?.length) return false;
                                              const r = el.getBoundingClientRect(); return (r.width < 24 || r.height < 24) && !inline(el) && near(el, r); })
                         .slice(0, 6).map(name);

  // Lignes trop longues (au-delà d'environ 90 caractères, la lecture fatigue)
  out.long_lines = mobile ? [] : leaves.filter(el => el.matches('p,li,dd,blockquote') &&
      el.getBoundingClientRect().width / (parseFloat(getComputedStyle(el).fontSize) * 0.5) > 95 && (el.innerText || '').length > 200).slice(0, 3).map(name);

  // Images cassées ou déformées
  const imgs = [...document.images].filter(vis);
  out.broken_images = imgs.filter(i => i.complete && i.naturalWidth === 0).slice(0, 5).map(i => i.getAttribute('src'));
  out.distorted_images = imgs.filter(i => { if (!i.naturalWidth) return false; const r = i.getBoundingClientRect(); const s = getComputedStyle(i);
      if (s.objectFit !== 'fill' || r.width < 24 || i.src.endsWith('.svg')) return false;
      return Math.abs((r.width / r.height) / (i.naturalWidth / i.naturalHeight) - 1) > 0.08; }).slice(0, 5).map(i => i.getAttribute('src'));

  // Cohérence du système de design
  const tally = f => { const m = new Map(); leaves.forEach(el => { const v = f(getComputedStyle(el)); if (v) m.set(v, (m.get(v) || 0) + 1); }); return m; };
  const sig = m => [...m.entries()].filter(([, n]) => n >= 2).length;  // une valeur vue une seule fois est souvent un cas à part
  const sizes = tally(s => s.fontSize), fams = tally(s => s.fontFamily.split(',')[0].replace(/["']/g, '').trim());
  const radii = new Map(); all.forEach(el => { const s = getComputedStyle(el); if (s.borderRadius !== '0px' && !s.borderRadius.includes('%') && !s.borderRadius.startsWith('9'))
                                                radii.set(s.borderRadius, (radii.get(s.borderRadius) || 0) + 1); });
  const accents = new Map(); targets.forEach(el => { const c = getComputedStyle(el).backgroundColor; const m = c.match(/\d+/g);
      if (!m || (m[3] !== undefined && +m[3] === 0)) return; const [r, g, b] = m.map(Number); if (Math.max(r, g, b) - Math.min(r, g, b) < 30) return;
      accents.set(c, (accents.get(c) || 0) + 1); });
  out.design = {font_sizes: sig(sizes), fonts: fams.size, radii: sig(radii), button_colors: accents.size};
  return out;
}
"""

# Libellés à ne jamais cliquer pendant l'exploration : on travaille sur une copie de test, mais une
# déconnexion ou une suppression fausserait la suite du parcours.
RISKY = re.compile(r"supprim|effac|delete|remove|retir|déconn|deconn|logout|log out|sign out|quitter|payer|pay|acheter|"
                   r"commander|valider la commande|envoyer|send|vider|reset|réinitialis", re.I)

FUNC_JS = r"""
() => {
  const vis = el => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el);
                      if (el.checkVisibility && !el.checkVisibility({contentVisibilityAuto: true, opacityProperty: true, visibilityProperty: true})) return false;
                      return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const label = el => (el.innerText || el.getAttribute('aria-label') || el.title || el.value || '').trim().replace(/\s+/g, ' ').slice(0, 40);
  const buttons = [...document.querySelectorAll('button, [role=button], a[href="#"], a[href^="javascript"]')]
    .filter(el => vis(el) && !el.disabled && el.getAttribute('aria-disabled') !== 'true' && !(el.closest('form') && el.type !== 'button'))
    .map((el, i) => { el.setAttribute('data-aiu', i); return {id: i, label: label(el)}; });
  const links = [...new Set([...document.querySelectorAll('a[href]')].map(a => a.href))];
  const forms = [...document.querySelectorAll('form')].filter(vis).map(f => ({
    name: f.getAttribute('aria-label') || f.id || f.getAttribute('action') || 'formulaire',
    // Un seul champ texte : Entrée envoie le formulaire (soumission implicite HTML), c'est un usage normal (recherche).
    has_submit: !!f.querySelector('button:not([type=button]):not([type=reset]), input[type=submit], input[type=image]') ||
                f.querySelectorAll('input:not([type=hidden]):not([type=checkbox]):not([type=radio]):not([type=button]), select, textarea').length === 1 }));
  // Chargements visibles à l'écran seulement : un squelette plus bas peut attendre qu'on défile (chargement paresseux).
  const onScreen = el => { const r = el.getBoundingClientRect(); return r.bottom > 0 && r.top < innerHeight; };
  const busy = [...document.querySelectorAll('[aria-busy=true], .spinner, .loading, .loader, [class*="skeleton"], [role=progressbar]')].filter(el => vis(el) && onScreen(el)).length
             + ([...document.querySelectorAll('body *')].some(el => vis(el) && el.children.length === 0 && /^(chargement|loading)\b/i.test((el.innerText || '').trim())) ? 1 : 0);
  return {buttons, links, forms, busy};
}
"""

OBSERVE_JS = """
() => { window.__aiu = {mut: 0, t0: location.href};
  // Actions sans effet visible dans un navigateur sans écran : on les intercepte pour les compter.
  window.print = () => { window.__aiu.mut += 1; };
  new MutationObserver(l => { window.__aiu.mut += l.length; }).observe(document.documentElement,
    {subtree: true, childList: true, attributes: true, characterData: true}); }
"""


async def _launch(p):
    from .tools import _launch as launch
    return await launch(p)


def _url(base: str, page: str) -> str:
    return base.rstrip("/") + (page if page.startswith("/") else "/" + page)


# Contraste des textes (WCAG 1.4.3), calculé sur le fond réel (premier ancêtre opaque). Sert au mode
# sombre : axe-core mesure le thème clair, ici on compare le thème sombre que le site propose lui-même.
CONTRAST_JS = r"""
() => {
  const rgb = (c) => { const m = c.match(/rgba?\(([^)]+)\)/); if (!m) return null;
    const p = m[1].split(/[ ,\/]+/).filter(Boolean).map(Number); return {r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1}; };
  const lum = (c) => { const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
    return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b); };
  const bgOf = (el) => { for (let e = el; e; e = e.parentElement) { const s = getComputedStyle(e);
      if (s.backgroundImage !== 'none') return null; const c = rgb(s.backgroundColor); if (c && c.a > 0.9) return c; }
    return rgb(getComputedStyle(document.documentElement).backgroundColor) || {r: 255, g: 255, b: 255, a: 1}; };
  const out = []; let n = 0;
  const pageBg = rgb(getComputedStyle(document.body).backgroundColor);
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const seen = new Set();
  while (w.nextNode()) {
    const t = w.currentNode, el = t.parentElement; const txt = t.textContent.trim();
    if (!el || txt.length < 2 || seen.has(el)) continue; seen.add(el);
    if (el.checkVisibility && !el.checkVisibility({opacityProperty: true, visibilityProperty: true})) continue;
    const r = el.getBoundingClientRect(); if (r.width < 2 || r.height < 2) continue;
    const s = getComputedStyle(el); const fg = rgb(s.color), bg = bgOf(el); if (!fg || !bg || fg.a < 0.5) continue;
    n++;
    const L1 = lum(fg), L2 = lum(bg); const ratio = (Math.max(L1, L2) + 0.05) / (Math.min(L1, L2) + 0.05);
    const size = parseFloat(s.fontSize), bold = parseInt(s.fontWeight) >= 700;
    const need = (size >= 24 || (bold && size >= 18.66)) ? 3 : 4.5;
    if (ratio < need) out.push(`« ${txt.slice(0, 40)} » ${ratio.toFixed(1)}:1`);
  }
  return {low: out.slice(0, 12), count: out.length, texts: n, bg: pageBg ? `${pageBg.r},${pageBg.g},${pageBg.b}` : ''};
}
"""


# Traduction et formats locaux (page en français) : libellés d'interface restés en anglais, montants et
# dates au format anglo-saxon. Seuls des mots d'interface courants comptent, pour éviter les noms propres.
I18N_JS = r"""
() => {
  const lang = (document.documentElement.lang || '').toLowerCase().slice(0, 2);
  if (lang !== 'fr') return {lang, untranslated: [], formats: []};
  const EN = /^(submit|cancel|delete|remove|save|edit|close|search|loading\.{0,3}|load more|next|previous|back|send|reset|clear|sign in|sign up|log in|log out|logout|login|register|add|update|confirm|yes|no|continue|learn more|read more|show more|see all|view all|download|upload|share|settings|profile|home|filter|sort|apply|error|success|warning|required|optional|no results( found)?|something went wrong|try again|please wait\.{0,3}|select( an option)?|choose|today|yesterday|tomorrow)$/i;
  const vis = (el) => !el.checkVisibility || el.checkVisibility();
  const un = new Set();
  for (const el of document.querySelectorAll('button, a, label, th, legend, option, [role=button], h1, h2, h3, h4, p, span, li, td')) {
    if (!vis(el) || el.closest('code, pre, [translate=no], [lang]:not(html)')) continue;
    const t = (el.children.length ? [...el.childNodes].filter(n => n.nodeType === 3).map(n => n.textContent).join(' ') : el.textContent).trim();
    if (t && EN.test(t)) un.add(t);
  }
  for (const el of document.querySelectorAll('input[placeholder], textarea[placeholder], input[type=submit][value], [aria-label], [title]')) {
    if (!vis(el)) continue;
    for (const v of [el.getAttribute('placeholder'), el.type === 'submit' ? el.value : null, el.getAttribute('aria-label'), el.getAttribute('title')])
      if (v && EN.test(v.trim())) un.add(v.trim());
  }
  const text = document.body.innerText;
  const formats = [];
  const amount = text.match(/(?:\$|€|£)\s?\d{1,3}(?:,\d{3})+(?:\.\d{2})?|\b\d{1,3}(?:,\d{3})+\.\d{2}\s?(?:€|EUR|\$)|\b\d+\.\d{2}\s?(?:€|EUR)\b/);
  if (amount) formats.push(`montant au format anglais « ${amount[0]} » (en français : 1 234,50 €)`);
  const us = text.match(/\b(0?[1-9]|1[0-2])\/(1[3-9]|2\d|3[01])\/(19|20)\d{2}\b/);
  if (us) formats.push(`date au format américain « ${us[0]} » (en français : jour/mois/année)`);
  const ampm = text.match(/\b(1[0-2]|0?[1-9])(:[0-5]\d)?\s?(AM|PM)\b/);
  if (ampm) formats.push(`heure au format anglais « ${ampm[0]} » (en français : 14 h 30)`);
  return {lang, untranslated: [...un].slice(0, 8), formats};
}
"""


async def dark_mode_check(pg) -> dict | None:
    """Si le site change d'apparence en thème sombre, liste les textes devenus illisibles dans ce thème."""
    try:
        light = await pg.evaluate(CONTRAST_JS)
        await pg.emulate_media(color_scheme="dark")
        await pg.wait_for_timeout(150)
        dark = await pg.evaluate(CONTRAST_JS)
    finally:
        await pg.emulate_media(color_scheme="light")
    if light["bg"] == dark["bg"]:
        return None  # pas de thème sombre proposé : rien à comparer
    new = [x for x in dark["low"] if x.split(" » ")[0] not in {y.split(" » ")[0] for y in light["low"]}]
    return {"low": new, "count": max(0, dark["count"] - light["count"])}


async def ui_audit(base_url: str, pages: list[str], widths=(390, 768, 1280)) -> dict:
    from playwright.async_api import async_playwright
    res: dict = {}
    async with async_playwright() as p:
        browser = await _launch(p)
        try:
            for w in widths:
                ctx = await browser.new_context(viewport={"width": w, "height": 844 if w < 600 else 900},
                                                has_touch=w < 600, **auth.context_options())
                pg = await ctx.new_page()
                for page in pages:
                    try:
                        await pg.goto(_url(base_url, page), wait_until="networkidle", timeout=45_000)
                        await pg.wait_for_timeout(300)
                        vp = "mobile" if w < 600 else "tablette" if w < 1000 else "bureau"
                        res.setdefault(page, {})[vp] = await pg.evaluate(UI_JS, [w < 600, w])
                        if vp == "bureau":
                            i18n = await pg.evaluate(I18N_JS)
                            if i18n["untranslated"]:
                                res[page][vp]["untranslated"] = i18n["untranslated"]
                            if i18n["formats"]:
                                res[page][vp]["local_formats"] = i18n["formats"]
                        if vp == "mobile":
                            dm = await dark_mode_check(pg)
                            if dm and dm["low"]:
                                res[page][vp]["dark_low_contrast"] = dm["low"]
                    except Exception as e:  # noqa: BLE001
                        res.setdefault(page, {})["erreur"] = str(e).splitlines()[0][:160]
                await ctx.close()
        finally:
            await browser.close()
    return res


# Fenêtre modale visible (WAI-ARIA dialog) : elle doit se fermer avec Échap.
MODAL_JS = """() => [...document.querySelectorAll('[role=dialog],[role=alertdialog],dialog[open],[aria-modal=true]')]
  .some(d => (d.checkVisibility ? d.checkVisibility() : d.offsetParent !== null) && d.getBoundingClientRect().width > 0)"""


async def _probe_button(ctx, url: str, bid: int, label: str) -> str | None:
    """Clique un bouton sur une page fraîche ; renvoie un problème, ou None s'il fait quelque chose."""
    pg = await ctx.new_page()
    errors: list[str] = []
    reqs: list[str] = []
    pg.on("pageerror", lambda e: errors.append(str(e).splitlines()[0][:120]))
    pg.on("dialog", lambda d: asyncio.ensure_future(d.dismiss()))
    try:
        await pg.goto(url, wait_until="networkidle", timeout=30_000)
        await pg.evaluate(FUNC_JS)  # pose les mêmes repères data-aiu
        await pg.evaluate(OBSERVE_JS)
        pg.on("request", lambda r: reqs.append(r.url))
        # Sécurité sur une vraie appli : aucune écriture ne part pendant l'exploration. Toute requête qui
        # modifierait des données (POST, PUT, PATCH, DELETE, actions serveur) est bloquée avant le serveur ;
        # qu'elle ait été tentée prouve déjà que le bouton fait quelque chose.
        writes: list[str] = []

        async def guard(route):
            if route.request.method in ("GET", "HEAD", "OPTIONS"):
                await route.continue_()
            else:
                writes.append(f"{route.request.method} {route.request.url}")
                await route.abort()
        await pg.route("**/*", guard)
        popups: list = []
        pg.on("download", lambda d: popups.append(d))  # un export qui télécharge un fichier agit
        on_popup = lambda pop: popups.append(pop)  # noqa: E731
        ctx.on("page", on_popup)
        errors.clear()  # seules comptent les erreurs déclenchées par le clic
        el = pg.locator(f"[data-aiu='{bid}']")
        if not await el.count():
            return None
        await el.first.click(timeout=4_000)
        await pg.wait_for_timeout(700)
        ctx.remove_listener("page", on_popup)
        st = await pg.evaluate("() => ({mut: window.__aiu ? window.__aiu.mut : 1, moved: !window.__aiu || location.href !== window.__aiu.t0})")
        if writes:
            return None  # il agit (écriture bloquée par nous : l'erreur éventuelle qui suit vient de ce blocage)
        if errors:
            return f"le bouton « {label} » déclenche une erreur JavaScript : {errors[0]}"
        if not st["mut"] and not st["moved"] and not reqs and not popups:
            return f"le bouton « {label} » ne fait rien quand on clique"
        if await pg.evaluate(MODAL_JS):
            await pg.keyboard.press("Escape")
            await pg.wait_for_timeout(350)
            if await pg.evaluate(MODAL_JS):
                return f"MODALE la fenêtre ouverte par « {label} » ne se ferme pas avec Échap"
        return None
    except Exception:  # noqa: BLE001  (bouton recouvert, page qui change : pas un défaut avéré)
        return None
    finally:
        await pg.close()


# Champs de formulaire : bon clavier sur mobile (type) et saisie automatique (WCAG 1.3.5, autocomplete).
FORM_JS = r"""
() => {
  const out = {type: [], autocomplete: []};
  const KINDS = [
    [/e-?mail|courriel|adresse (é|e)lectronique/i, 'email', 'email', 'email'],
    [/t(é|e)l(é|e)phone|portable|mobile|phone|\btel\b/i, 'tel', 'tel', 'tel'],
    [/mot de passe|password|mdp/i, 'password', null, 'current-password new-password'],
    [/code postal|postal|zip/i, null, null, 'postal-code'],
    [/pr(é|e)nom|first.?name|given/i, null, null, 'given-name'],
    [/^(nom|nom de famille|last.?name|family.?name)\b/i, null, null, 'family-name'],
    [/^(nom complet|full.?name|votre nom|name)$/i, null, null, 'name'],
    [/adresse(?! (é|e)lectronique| e-?mail)|address|rue/i, null, null, 'street-address address-line1'],
    [/ville|city/i, null, null, 'address-level2'],
  ];
  for (const el of document.querySelectorAll('input, textarea')) {
    const t = (el.getAttribute('type') || 'text').toLowerCase();
    if (['hidden','submit','button','checkbox','radio','file','range','color','search','image','reset','date','time','number'].includes(t)) continue;
    if (el.checkVisibility && !el.checkVisibility()) continue;
    let label = el.getAttribute('aria-label') || '';
    if (!label && el.id) { const l = document.querySelector(`label[for="${CSS.escape(el.id)}"]`); if (l) label = l.innerText; }
    if (!label && el.closest('label')) label = el.closest('label').innerText;
    label = (label || el.getAttribute('placeholder') || el.name || el.id || '').trim().replace(/\s+/g, ' ');
    const hay = label + ' ' + (el.name || '') + ' ' + (el.id || '');
    const ac = (el.getAttribute('autocomplete') || '').toLowerCase();
    for (const [re, wantType, , wantAc] of KINDS) {
      if (!re.test(label) && !re.test(el.name || '') && !re.test(el.id || '')) continue;
      if (wantType && t !== wantType && !(wantType === 'password' && t === 'text' && el.dataset.reveal !== undefined))
        out.type.push(`« ${label.slice(0, 40)} » : type=${t} au lieu de ${wantType}`);
      if (!ac && wantAc) out.autocomplete.push(`« ${label.slice(0, 40)} » : autocomplete="${wantAc.split(' ')[0]}" manquant`);
      break;
    }
  }
  out.type = out.type.slice(0, 5); out.autocomplete = out.autocomplete.slice(0, 6);
  return out;
}
"""


# Résilience (idée des agents de « chaos testing ») : l'API répond en erreur, la page le dit-elle ?
ERR_RE = re.compile(r"erreur|impossible|indisponible|réessa|reessa|échec|echec|hors ligne|problème|souci|"
                    r"error|unavailable|failed|try again|retry|oops|went wrong", re.I)
TRACKERS = re.compile(r"google-analytics|googletagmanager|plausible|segment|sentry|hotjar|posthog|clarity\.ms|doubleclick")


async def _api_failure(ctx, url: str, normal_text: str) -> str | None:
    """Recharge la page avec toutes ses requêtes fetch/XHR en 503 ; renvoie un problème si l'échec reste muet."""
    pg = await ctx.new_page()
    errors: list[str] = []
    pg.on("pageerror", lambda e: errors.append(str(e).splitlines()[0][:100]))

    async def fail(route):
        r = route.request
        if r.resource_type in ("fetch", "xhr") and not TRACKERS.search(r.url):
            await route.fulfill(status=503, content_type="application/json", body='{"error":"service indisponible"}')
        else:
            await route.continue_()
    try:
        await pg.route("**/*", fail)
        await pg.goto(url, wait_until="domcontentloaded", timeout=30_000)
        await pg.wait_for_timeout(3_500)
        text = await pg.inner_text("body")
        info = await pg.evaluate(FUNC_JS)
    except Exception:  # noqa: BLE001
        return None
    finally:
        await pg.close()
    said = any(m.group(0).lower() not in normal_text.lower() for m in ERR_RE.finditer(text))
    if said:
        return None
    why = "chargement sans fin" if info["busy"] else "rien ne le signale à l'utilisateur"
    return f"quand l'API répond en erreur, {why}" + (f" (erreur JavaScript : {errors[0]})" if errors else "")


async def _not_found(ctx, base_url: str) -> str | None:
    """Une adresse qui n'existe pas doit donner une vraie page 404 utile (Front-End Checklist)."""
    pg = await ctx.new_page()
    try:
        home = await pg.goto(_url(base_url, "/"), wait_until="domcontentloaded", timeout=30_000)
        await pg.wait_for_timeout(800)
        home_text = (await pg.inner_text("body")).strip()
        r = await pg.goto(_url(base_url, "/cette-page-n-existe-pas-aiu"), wait_until="domcontentloaded", timeout=30_000)
        await pg.wait_for_timeout(800)
        text = (await pg.inner_text("body")).strip()
        links = await pg.locator("a[href]").count()
    except Exception:  # noqa: BLE001
        return None
    finally:
        await pg.close()
    if not home or home.status >= 400:
        return None
    status = r.status if r else 0
    if text == home_text or (status == 200 and not re.search(r"404|introuvable|n'existe|not found|existe pas", text, re.I)):
        return "une adresse qui n'existe pas affiche une autre page sans dire « introuvable » (pas de page 404)"
    if status != 404 and not re.search(r"404|introuvable|n'existe|not found|existe pas", text, re.I):
        return None
    if re.search(r"Error response|Error code: 404|Cannot GET|^404 Not Found\s*(nginx)?$", text, re.I):
        return None  # page par défaut du serveur de développement : l'hébergeur en sert souvent une autre
    if len(text.split()) < 4 or links == 0:
        return "la page 404 est vide ou n'offre aucun lien pour repartir (accueil, recherche)"
    return None


async def functional_audit(base_url: str, pages: list[str], max_buttons: int = 12, max_links: int = 60) -> dict:
    from playwright.async_api import async_playwright
    host = urlparse(base_url).netloc
    res: dict = {"pages": {}, "dead_links": []}
    all_links: set[str] = set()
    async with async_playwright() as p:
        browser = await _launch(p)
        ctx = await browser.new_context(viewport={"width": 1280, "height": 900}, **auth.context_options())
        try:
            for page in pages:
                url = _url(base_url, page)
                pg = await ctx.new_page()
                errs, failed, api_calls = [], [], []
                pg.on("request", lambda r, api_calls=api_calls: api_calls.append(r.url)
                      if r.resource_type in ("fetch", "xhr") and not TRACKERS.search(r.url) else None)
                pg.on("pageerror", lambda e, errs=errs: errs.append(str(e).splitlines()[0][:140]))
                pg.on("console", lambda m, errs=errs: errs.append("console : " + m.text[:140])
                      if m.type == "error" and not m.text.startswith("Failed to load resource") else None)
                pg.on("response", lambda r, failed=failed: failed.append(f"{r.status} {r.url}")
                      if r.status >= 400 and urlparse(r.url).netloc == host and not r.url.endswith("favicon.ico") else None)
                pg.on("requestfailed", lambda r, failed=failed: failed.append(f"échec {r.url}")
                      if urlparse(r.url).netloc == host and not any(f.endswith(" " + r.url) for f in failed) else None)
                try:
                    await pg.goto(url, wait_until="networkidle", timeout=45_000)
                    await pg.wait_for_timeout(2_500)
                    info = await pg.evaluate(FUNC_JS)
                    info["fields"] = await pg.evaluate(FORM_JS)
                    normal_text = await pg.inner_text("body")
                except Exception as e:  # noqa: BLE001
                    res["pages"][page] = {"erreur": str(e).splitlines()[0][:160]}
                    await pg.close()
                    continue
                await pg.close()
                for link in info["links"]:
                    u = urlparse(link)
                    if u.netloc == host and u.scheme in ("http", "https"):
                        all_links.add(link.split("#")[0])
                dead_buttons = []
                for b in [b for b in info["buttons"] if not RISKY.search(b["label"])][:max_buttons]:
                    issue = await _probe_button(ctx, url, b["id"], b["label"] or f"#{b['id']}")
                    if issue:  # deuxième essai : un défaut doit se reproduire pour compter (pas de faux bloquant)
                        issue = await _probe_button(ctx, url, b["id"], b["label"] or f"#{b['id']}")
                    if issue:
                        dead_buttons.append(issue)
                res["pages"][page] = {
                    "js_errors": list(dict.fromkeys(e for e in errs if "favicon" not in e))[:5],
                    "failed_requests": list(dict.fromkeys(failed))[:5],
                    "dead_buttons": dead_buttons[:6],
                    "stuck_loading": bool(info["busy"]),
                    "forms_without_submit": [f["name"] for f in info["forms"] if not f["has_submit"]][:3],
                    "field_types": info["fields"]["type"],
                    "field_autocomplete": info["fields"]["autocomplete"],
                    "buttons_tested": min(len(info["buttons"]), max_buttons),
                    "api_failure": await _api_failure(ctx, url, normal_text) if api_calls else None,
                }
        finally:
            await ctx.close()
            await browser.close()
    try:
        async with async_playwright() as p:
            browser = await _launch(p)
            ctx = await browser.new_context(**auth.context_options())
            res["not_found"] = await _not_found(ctx, base_url)
            await browser.close()
    except Exception:  # noqa: BLE001
        res["not_found"] = None
    # Liens internes morts (une requête par lien, cookie de session compris)
    def status(link: str) -> str | None:
        import urllib.error
        import urllib.request
        req = urllib.request.Request(link, headers={"User-Agent": "app-improver", **auth.headers()})
        try:
            with urllib.request.urlopen(req, timeout=15):  # noqa: S310 (appli locale)
                return None
        except urllib.error.HTTPError as e:
            return f"{e.code} {urlparse(link).path or '/'}" if e.code >= 400 else None
        except Exception:  # noqa: BLE001
            return f"injoignable {urlparse(link).path or '/'}"
    for link in sorted(all_links)[:max_links]:
        st = await asyncio.to_thread(status, link)
        if st:
            res["dead_links"].append(st)
    return res


async def ux_audit(base_url: str, pages: list[str]) -> dict:
    return {"interface": await ui_audit(base_url, pages), "fonctions": await functional_audit(base_url, pages)}


# Seuils de cohérence : au-delà, le style part dans tous les sens (référence : échelles typographiques
# usuelles de 5 à 7 tailles, une ou deux polices, deux ou trois rayons, une ou deux couleurs d'action).
DESIGN_LIMITS = {"font_sizes": 8, "fonts": 3, "radii": 4, "button_colors": 3}


def issues(a: dict | None) -> list[dict]:
    """Liste à plat : {code, page, severity, detail}."""
    if not a:
        return []
    out = []

    def add(code, page, sev, detail):
        out.append({"code": code, "page": page, "severity": sev, "detail": detail})

    for page, by in (a.get("interface") or {}).items():
        for vp, u in by.items():
            if not isinstance(u, dict):
                continue
            where = f"{page} ({vp})"
            if u.get("horizontal_scroll"):
                add("ui_horizontal_scroll", where, "haute", "la page défile à l'horizontale" +
                    (f" (déborde : {', '.join(u['overflowing'][:2])})" if u.get("overflowing") else ""))
            for k, code, sev, txt in (("overlapping_text", "ui_overlap", "haute", "textes qui se chevauchent"),
                                      ("clipped_text", "ui_clipped", "moyenne", "texte coupé"),
                                      ("broken_images", "ui_broken_image", "haute", "image cassée"),
                                      ("distorted_images", "ui_distorted_image", "moyenne", "image déformée"),
                                      ("small_targets", "ui_small_target", "moyenne", "cible trop petite (< 24 px, WCAG 2.5.8)"),
                                      ("untranslated", "ui_untranslated", "moyenne", "texte d'interface resté en anglais sur une page en français"),
                                      ("local_formats", "ui_local_format", "basse", "format non français"),
                                      ("dark_low_contrast", "ui_dark_contrast", "moyenne", "texte peu lisible en thème sombre (contraste < 4,5:1)"),
                                      ("small_text", "ui_small_text", "basse", "texte < 12 px sur mobile"),
                                      ("long_lines", "ui_long_lines", "basse", "lignes trop longues (> 90 caractères)")):
                if u.get(k):
                    add(code, where, sev, f"{txt} ×{len(u[k])} : {', '.join(map(str, u[k][:3]))}")
            d = u.get("design") or {}
            over = [f"{k} {d[k]} (max {lim})" for k, lim in DESIGN_LIMITS.items() if d.get(k, 0) > lim]
            if over and vp == "bureau":
                add("ui_inconsistent", page, "basse", "système de design dispersé : " + ", ".join(over))
    f = a.get("fonctions") or {}
    if f.get("not_found"):
        add("fn_no_404", "/", "basse", f["not_found"])
    for page, r in (f.get("pages") or {}).items():
        if "erreur" in r:
            add("fn_page_error", page, "haute", f"la page ne se charge pas : {r['erreur']}")
            continue
        for e in r.get("js_errors", []):
            add("fn_js_error", page, "haute", f"erreur JavaScript au chargement : {e}")
        for e in r.get("failed_requests", []):
            add("fn_failed_request", page, "haute", f"requête en échec : {e}")
        for e in r.get("dead_buttons", []):
            if e.startswith("MODALE "):
                add("fn_modal_escape", page, "moyenne", e[7:] + " (clavier, WCAG 2.1.2)")
            else:
                add("fn_dead_button", page, "haute", e)
        if r.get("stuck_loading"):
            add("fn_stuck_loading", page, "haute", "un indicateur de chargement reste affiché après 2,5 s de calme réseau")
        if r.get("api_failure"):
            add("fn_silent_api_failure", page, "moyenne", r["api_failure"])
        for x in r.get("field_types", []):
            add("fn_field_type", page, "moyenne", f"champ au mauvais type (mauvais clavier sur mobile, pas de vérification) : {x}")
        if r.get("field_autocomplete"):
            add("fn_autocomplete", page, "basse", "saisie automatique absente (WCAG 1.3.5) : " + "; ".join(r["field_autocomplete"][:4]))
        for name in r.get("forms_without_submit", []):
            add("fn_form_no_submit", page, "moyenne", f"formulaire « {name} » sans bouton d'envoi")
    for link in f.get("dead_links", []):
        add("fn_dead_link", "site", "haute", f"lien interne mort : {link}")
    return out


def counts(a: dict | None) -> dict:
    c: dict = {}
    for i in issues(a):
        c[i["code"]] = c.get(i["code"], 0) + 1
    return c


def still_high(before: dict | None, after: dict | None) -> list[str]:
    """Défauts hauts présents au départ et encore là à la fin (non corrigés, ou recassés par un commit suivant)."""
    if not before or not after:
        return []
    b = {(i["code"], i["page"]) for i in issues(before) if i["severity"] == "haute"}
    return [f"{i['code']} sur {i['page']} : {i['detail']}" for i in issues(after)
            if i["severity"] == "haute" and (i["code"], i["page"]) in b][:6]


def ux_gate(before: dict | None, after: dict | None) -> list[str]:
    """Bloque une PR qui ajoute un défaut d'interface ou casse une fonction qui marchait."""
    if not before or not after:
        return []
    b, a = counts(before), counts(after)
    regs = []
    for code, n in a.items():
        if code in ("ui_inconsistent", "ui_long_lines", "ui_small_text", "fn_autocomplete", "fn_no_404"):
            continue  # signalés, pas bloquants : affaire de goût et de contexte
        if n > b.get(code, 0):
            ex = next(i["detail"] for i in reversed(issues(after)) if i["code"] == code)
            regs.append(f"interface/fonctions : {code} {b.get(code, 0)} → {n} (ex. {ex})")
    return regs


def summary(a: dict | None, limit: int = 25) -> str:
    iss = issues(a)
    if not iss:
        return "Aucun défaut d'interface ni de fonction détecté par le contrôle automatique."
    order = {"haute": 0, "moyenne": 1, "basse": 2}
    iss.sort(key=lambda i: order[i["severity"]])
    lines = [f"- [{i['severity']}] {i['page']} : {i['detail']}" for i in iss[:limit]]
    if len(iss) > limit:
        lines.append(f"- … et {len(iss) - limit} autres")
    return "\n".join(lines)


def describe(a: dict | None, fix: bool = True) -> str:
    if not a:
        return ""
    n = len(issues(a))
    head = f"Contrôle interface et fonctions au départ (outil ux_check) : {n} défaut(s).\n{summary(a)}\n"
    if not fix:
        return head + ("Vérifie chaque constat dans le code (cause exacte, fichier:ligne) et reporte-le dans les "
                       "findings, avec les fonctions qui manquent (guide fonctionnalites.md).") if n else ""
    return (head +
            "À FAIRE dans cette passe : corrige d'abord ce qui est cassé (fonctions, haute), puis la mise "
            "en page. Un commit par défaut. Pour un bouton qui ne fait rien, cherche ce qu'il devait faire "
            "(libellé, code mort, gestionnaire manquant) avant de le brancher ou de le retirer ; ne retire "
            "jamais une fonction sans le dire dans follow_ups. Pour chaque fonction réparée, ajoute un parcours qui "
            "le prouve dans .github/app-improver-parcours.json (outil run_journeys) : il sera rejoué à chaque PR.") if n else ""


def render_table(before: dict | None, after: dict | None) -> str:
    if not before:
        return ""
    b, a = counts(before), counts(after) if after else {}
    codes = sorted(set(b) | set(a))
    if not codes:
        return "**Interface et fonctions** : aucun défaut détecté avant ni après.\n"
    rows = ["| Défaut | Avant | Après |", "|---|---|---|"] + [f"| `{c}` | {b.get(c, 0)} | {a.get(c, '–') if after else '–'} |" for c in codes]
    return "**Interface et fonctions**\n\n" + "\n".join(rows) + "\n"
