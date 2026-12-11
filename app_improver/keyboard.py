"""Navigation au clavier (WCAG 2.1.1, 2.4.7, 2.4.11 « focus non masqué », 2.1.2 « pas de piège »).

axe-core lit le DOM mais ne tape jamais Tab : il ne voit ni un bouton en <span onclick> impossible à
atteindre au clavier, ni un focus invisible, ni un champ caché sous un bandeau collant. On parcourt
donc la page avec la touche Tab, comme le recommandent les guides de test WCAG 2.2.
"""
from __future__ import annotations

UNREACHABLE_JS = """
() => {
  const focusable = el => el.closest('a[href],button,input,select,textarea,summary,[tabindex]:not([tabindex="-1"]),[contenteditable="true"]');
  const out = [];
  for (const el of document.querySelectorAll('body *')) {
    const st = getComputedStyle(el);
    const clickable = el.onclick || el.getAttribute('onclick') || (st.cursor === 'pointer' && !focusable(el.parentElement || el));
    if (!clickable || focusable(el)) continue;
    // Désactivé (bouton « Précédent » grisé, lien aria-disabled) ou inerte : personne ne doit pouvoir
    // l'activer, souris comprise. Ce n'est pas un défaut clavier.
    if (el.closest('[disabled],[aria-disabled="true"],[inert]') || st.pointerEvents === 'none') continue;
    // <label for> ou label qui entoure un champ : le clavier atteint le champ, c'est le bon comportement
    // (zone de dépôt de fichier, case à cocher stylée).
    // Le champ doit rester atteignable : un input display:none ne l'est pas (vrai défaut), un sr-only l'est.
    const lab = el.closest('label'), ctl = lab && (lab.control || lab.querySelector('input,select,textarea'));
    if (ctl && !ctl.disabled && (!ctl.checkVisibility || ctl.checkVisibility())) continue;
    const r = el.getBoundingClientRect();
    if (r.width < 4 || r.height < 4 || st.visibility === 'hidden') continue;
    if (el.parentElement && out.some(o => o.el.contains(el))) continue;
    out.push({el, html: el.outerHTML.slice(0, 120)});
  }
  return {count: out.length, examples: out.slice(0, 4).map(o => o.html)};
}
"""

FOCUS_JS = """
() => {
  const el = document.activeElement;
  if (!el || el === document.body) return null;
  const st = getComputedStyle(el);
  const r = el.getBoundingClientRect();
  const visible = (st.outlineStyle !== 'none' && parseFloat(st.outlineWidth) > 0) || st.boxShadow !== 'none'
    || el.matches(':focus-visible') && (st.textDecorationLine.includes('underline') && el.tagName !== 'A');
  // Focus masqué : on vise quelques points de l'élément ; s'ils tombent tous sur un autre élément
  // (bandeau collant, fenêtre de cookies), le focus est caché (2.4.11).
  let hidden = false;
  if (r.width && r.height && r.bottom > 0 && r.top < innerHeight) {
    const pts = [[.5,.5],[.2,.5],[.8,.5],[.5,.2],[.5,.8]].map(([x,y]) => [r.left + r.width*x, r.top + r.height*y]);
    hidden = pts.every(([x,y]) => { const h = document.elementFromPoint(x,y); return h && !el.contains(h) && !h.contains(el); });
  }
  const label = (el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') + ' « ' + (el.innerText || el.value || el.getAttribute('aria-label') || '').trim().slice(0, 30) + ' »');
  return {label, visible, hidden};
}
"""


async def keyboard_audit(page, max_tabs: int = 40) -> dict:
    """Parcourt la page au clavier. page : page Playwright déjà chargée."""
    unreachable = await page.evaluate(UNREACHABLE_JS)
    seen, invisible, hidden, trap = [], [], [], False
    await page.mouse.click(1, 1)
    repeat = 0
    for _ in range(max_tabs):
        await page.keyboard.press("Tab")
        f = await page.evaluate(FOCUS_JS)
        if not f:
            repeat = 0  # le focus est sorti de la page (barre du navigateur) : pas de piège
            continue
        if seen and f["label"] == seen[-1]:
            repeat += 1
            if repeat < 3:
                continue
            # Tab reste sur le même élément. Un champ date/heure, un lecteur vidéo ou un éditeur passent
            # leurs sous-parties avant de rendre la main : on insiste, puis on essaie Maj+Tab et Échap.
            # Piège seulement si rien ne fait sortir le focus (WCAG 2.1.2).
            f = await _escape(page, seen[-1])
            if f is None:
                trap = True
                break
            if not f:
                repeat = 0
                continue
        repeat = 0
        if f["label"] in seen[:1] and len(seen) > 2:
            break  # on a fait le tour de la page
        seen.append(f["label"])
        if not f["visible"]:
            invisible.append(f["label"])
        if f["hidden"]:
            hidden.append(f["label"])
    return {"focusable_reached": len(seen), "unreachable_clickables": unreachable,
            "focus_invisible": invisible[:6], "focus_invisible_count": len(invisible),
            "focus_obscured": hidden[:6], "keyboard_trap": trap}


async def _escape(page, label: str):
    """Renvoie le nouvel élément focalisé, {} si le focus a quitté la page, None si on est bloqué."""
    for key, n in (("Tab", 8), ("Shift+Tab", 3), ("Escape", 1)):
        for _ in range(n):
            await page.keyboard.press(key)
            f = await page.evaluate(FOCUS_JS)
            if not f:
                return {}
            if f["label"] != label:
                if key == "Tab":
                    return f
                await page.keyboard.press("Tab")  # on reprend le parcours vers l'avant
                g = await page.evaluate(FOCUS_JS)
                return g if g and g["label"] != label else {}
    return None


def summary(k: dict) -> list[str]:
    out = []
    if k["unreachable_clickables"]["count"]:
        out.append(f"{k['unreachable_clickables']['count']} élément(s) cliquable(s) inaccessibles au clavier "
                   f"(WCAG 2.1.1), ex. {k['unreachable_clickables']['examples'][0]}")
    if k["focus_invisible_count"]:
        out.append(f"{k['focus_invisible_count']} élément(s) sans focus visible (2.4.7), ex. {k['focus_invisible'][0]}")
    if k["focus_obscured"]:
        out.append(f"focus masqué par un autre élément (2.4.11) : {', '.join(k['focus_obscured'][:3])}")
    if k["keyboard_trap"]:
        out.append("piège au clavier : Tab reste bloqué sur un élément (2.1.2)")
    return out
