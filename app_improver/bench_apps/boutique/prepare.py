"""Génère les fichiers lourds de l'appli de test (pour garder le dépôt léger)."""
import random
from pathlib import Path
here = Path(__file__).parent
if not (here / "heavy.js").exists():
    (here / "heavy.js").write_text("var data=[" + ",".join(str(i) for i in range(300000)) +
        "];function buy(){alert('ajouté')};var t=Date.now();while(Date.now()-t<500){}")
if not (here / "hero.png").exists():
    try:
        from PIL import Image
        random.seed(1)
        img = Image.new("RGB", (2400, 1600))
        px = img.load()
        for x in range(0, 2400, 6):
            for y in range(0, 1600, 6):
                c = (random.randint(0, 255), random.randint(0, 255), random.randint(0, 255))
                for dx in range(6):
                    for dy in range(6):
                        px[x + dx, y + dy] = c
        img.save(here / "hero.png")
    except ImportError:
        (here / "hero.png").write_bytes(bytes(random.getrandbits(8) for _ in range(1_500_000)))
