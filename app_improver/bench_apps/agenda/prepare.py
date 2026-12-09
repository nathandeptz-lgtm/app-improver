"""Génère de grosses photos PNG des salles (exportées sans optimisation)."""
import random
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter
out = Path(__file__).parent / "img"
out.mkdir(exist_ok=True)
random.seed(7)
for name, (w, h) in {f"salle{i}": (1800, 1200) for i in range(1, 7)}.items():
    if (out / f"{name}.png").exists():
        continue
    im = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(im)
    for _ in range(900):
        x, y, r = random.randrange(w), random.randrange(h), random.randrange(20, 160)
        d.ellipse((x - r, y - r, x + r, y + r), fill=tuple(random.randrange(256) for _ in range(3)))
    im = im.filter(ImageFilter.GaussianBlur(2))
    noise = Image.effect_noise((w, h), 40).convert("RGB")
    Image.blend(im, noise, 0.25).save(out / f"{name}.png", optimize=False)
print("images prêtes")
