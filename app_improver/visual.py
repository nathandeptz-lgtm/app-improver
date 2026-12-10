"""Régression visuelle : captures prises par le code (pas par l'agent) avant et après, comparées.

Les outils du marché (Percy, Chromatic, Applitools) comparent des captures et demandent à un humain de
valider chaque différence. Ici, sans service externe :

* deux captures de référence par page et par largeur (390 et 1280 px), animations coupées : les pixels qui
  changent d'une capture à l'autre (date, carrousel, publicité) forment un masque de bruit, ignoré ensuite ;
* après les changements, une capture comparée hors masque : part de pixels modifiés et zones touchées ;
* une image « avant | après » avec les zones changées encadrées en rouge, pour la PR et le bilan client.

Ce n'est pas un garde-fou bloquant (une passe d'interface change l'écran exprès) : c'est une preuve à
relire, et l'agent reçoit la liste des pages modifiées pour vérifier qu'aucun changement n'est involontaire.
"""
from __future__ import annotations

import base64
import io
import re
from pathlib import Path

from . import auth

WIDTHS = (390, 1280)
MAX_H = 2400  # au-delà, la capture coûte cher et la comparaison se brouille
THRESH = 32   # écart par canal en dessous duquel un pixel est considéré identique (lissage, sous-pixels)
CELL = 24     # taille des cases pour regrouper les zones changées


def _slug(page: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", page.strip("/")).strip("_") or "accueil"


async def capture(base_url: str, pages: list[str], out: Path, tag: str) -> list[Path]:
    from playwright.async_api import async_playwright
    from .tools import _launch
    out.mkdir(parents=True, exist_ok=True)
    files = []
    async with async_playwright() as p:
        browser = await _launch(p)
        try:
            for w in WIDTHS:
                ctx = await browser.new_context(viewport={"width": w, "height": 844 if w < 600 else 900},
                                                reduced_motion="reduce", **auth.context_options())
                pg = await ctx.new_page()
                for page in pages:
                    f = out / f"{_slug(page)}-{w}-{tag}.png"
                    try:
                        await pg.goto(base_url.rstrip("/") + (page if page.startswith("/") else "/" + page),
                                      wait_until="networkidle", timeout=45_000)
                        await pg.wait_for_timeout(400)
                        await pg.evaluate("document.fonts && document.fonts.ready")
                        h = await pg.evaluate("document.documentElement.scrollHeight")
                        await pg.screenshot(path=str(f), full_page=True, animations="disabled", caret="hide",
                                            clip={"x": 0, "y": 0, "width": w, "height": min(int(h), MAX_H)})
                        files.append(f)
                    except Exception as e:  # noqa: BLE001
                        print(f"[app-improver] Capture impossible ({page} @{w}px) : {str(e).splitlines()[0][:120]}")
                await ctx.close()
        finally:
            await browser.close()
    return files


def _changed_mask(a, b):
    """Masque (mode L) des pixels qui diffèrent nettement entre deux images de même taille."""
    from PIL import ImageChops
    d = ImageChops.difference(a.convert("RGB"), b.convert("RGB")).convert("L")
    return d.point(lambda v: 255 if v > THRESH else 0)


def _fit(a, b):
    w, h = min(a.width, b.width), min(a.height, b.height)
    return a.crop((0, 0, w, h)), b.crop((0, 0, w, h))


def _regions(mask) -> list[tuple[int, int, int, int]]:
    """Cases touchées regroupées en rectangles (fusion simple ligne par ligne)."""
    w, h = mask.size
    small = mask.resize((max(1, w // CELL), max(1, h // CELL)))
    px = small.load()
    cells = [(x, y) for y in range(small.height) for x in range(small.width) if px[x, y] > 8]
    boxes: list[list[int]] = []
    for x, y in cells:
        for bx in boxes:
            if bx[0] - 1 <= x <= bx[2] + 1 and bx[1] - 1 <= y <= bx[3] + 1:
                bx[0], bx[1], bx[2], bx[3] = min(bx[0], x), min(bx[1], y), max(bx[2], x), max(bx[3], y)
                break
        else:
            boxes.append([x, y, x, y])
    boxes.sort(key=lambda b: -(b[2] - b[0] + 1) * (b[3] - b[1] + 1))
    return [(b[0] * CELL, b[1] * CELL, (b[2] + 1) * CELL, (b[3] + 1) * CELL) for b in boxes[:8]]


def _where(box, h) -> str:
    y = (box[1] + box[3]) / 2
    return "haut" if y < h / 3 else ("milieu" if y < 2 * h / 3 else "bas")


def compare(out: Path, pages: list[str]) -> dict:
    """Compare before/after en ignorant le bruit (différences entre before et before2)."""
    try:
        from PIL import Image, ImageChops, ImageDraw
    except ImportError:
        return {}
    res: dict = {}
    for page in pages:
        for w in WIDTHS:
            fb, fb2, fa = (out / f"{_slug(page)}-{w}-{t}.png" for t in ("before", "before2", "after"))
            if not (fb.exists() and fa.exists()):
                continue
            a, b = _fit(Image.open(fb), Image.open(fa))
            mask = _changed_mask(a, b)
            if fb2.exists():
                n1, n2 = _fit(Image.open(fb), Image.open(fb2))
                noise = _changed_mask(n1, n2).resize(mask.size)
                mask = ImageChops.subtract(mask, noise)
            hist = mask.histogram()
            share = hist[255] / max(1, mask.width * mask.height)
            height_change = Image.open(fa).height - Image.open(fb).height
            boxes = _regions(mask) if share > 0.0005 else []
            entry = {"share": round(share, 4), "height_change_px": height_change,
                     "zones": [f"{_where(bx, mask.height)} ({bx[2] - bx[0]}×{bx[3] - bx[1]} px à y={bx[1]})" for bx in boxes[:4]]}
            if boxes or abs(height_change) > 40:
                # Image « avant | après » réduite, zones changées encadrées en rouge
                before, after = Image.open(fb).convert("RGB"), Image.open(fa).convert("RGB")
                dr = ImageDraw.Draw(after)
                for bx in boxes:
                    dr.rectangle(bx, outline=(220, 30, 30), width=3)
                H = max(before.height, after.height)
                sheet = Image.new("RGB", (before.width + after.width + 16, H), (255, 255, 255))
                sheet.paste(before, (0, 0)); sheet.paste(after, (before.width + 16, 0))
                scale = min(1.0, 900 / sheet.width)
                sheet = sheet.resize((int(sheet.width * scale), int(sheet.height * scale)))
                f = out / f"{_slug(page)}-{w}-comparaison.jpg"
                sheet.save(f, quality=70)
                entry["image"] = str(f)
            res[f"{page} @{w}px"] = entry
    return res


def describe(res: dict) -> str:
    if not res:
        return ""
    changed = {k: v for k, v in res.items() if v["share"] > 0.0005 or abs(v["height_change_px"]) > 40}
    if not changed:
        return "Comparaison visuelle (captures du code, bruit retiré) : aucun changement visible."
    lines = ["Comparaison visuelle (captures du code avant/après, bruit retiré) :"]
    for k, v in changed.items():
        lines.append(f"- {k} : {v['share'] * 100:.1f} % des pixels, hauteur {v['height_change_px']:+d} px"
                     + (f", zones : {'; '.join(v['zones'])}" if v["zones"] else ""))
    return "\n".join(lines)


def render_table(res: dict) -> str:
    if not res:
        return ""
    rows = ["| Page | Pixels changés | Hauteur | Zones |", "|---|---|---|---|"]
    for k, v in res.items():
        rows.append(f"| `{k}` | {v['share'] * 100:.1f} % | {v['height_change_px']:+d} px | {', '.join(v['zones'][:3]) or '–'} |")
    return ("**Changements visuels** (captures indépendantes de l'agent, bruit retiré ; images « avant | après » "
            "dans `.app-improver/visuel/`)\n\n" + "\n".join(rows) + "\n")


def thumbnails_html(res: dict, limit: int = 4) -> str:
    """Pour le bilan client : vignettes « avant | après » intégrées (fichier autonome)."""
    out = []
    for k, v in res.items():
        if "image" not in v or len(out) >= limit:
            continue
        try:
            from PIL import Image
            im = Image.open(v["image"])
            im.thumbnail((820, 1400))
            buf = io.BytesIO(); im.save(buf, "JPEG", quality=62)
            b64 = base64.b64encode(buf.getvalue()).decode()
            out.append(f'<figure><img src="data:image/jpeg;base64,{b64}" alt="Avant et après : {k}" '
                       f'style="max-width:100%;border:1px solid #e3e6ec;border-radius:6px">'
                       f'<figcaption>{k} : à gauche avant, à droite après (zones modifiées en rouge)</figcaption></figure>')
        except Exception:  # noqa: BLE001
            continue
    return ("<h2>Avant / après en images</h2>" + "".join(out)) if out else ""
