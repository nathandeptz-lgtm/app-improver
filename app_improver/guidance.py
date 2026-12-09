"""Guides officiels de l'équipe Chrome (« Modern Web Guidance », Apache-2.0), lus à la demande.

Ce sont des fiches Markdown courtes et à jour (statut Baseline et versions de navigateurs inclus) sur
les techniques récentes : INP, Speculation Rules, content-visibility, priorités de chargement,
formulaires accessibles… On ne lance pas leur outil en ligne de commande : on lit seulement les fiches
(texte), mises en cache dans .app-improver/guidance.
Source : https://github.com/GoogleChrome/modern-web-guidance
"""
from __future__ import annotations

import re
import urllib.request
from pathlib import Path

RAW = "https://raw.githubusercontent.com/GoogleChrome/modern-web-guidance/main/skills/modern-web-guidance/guides/{cat}/{id}.md"

INDEX: dict[str, list[str]] = {
    "performance": ["batch-analytics-events", "break-up-long-tasks", "conditional-async-dependencies",
                    "defer-rendering-heavy-content", "defer-work-until-scroll-ends", "deliver-optimized-decorative-images",
                    "deprioritize-background-fetches", "efficient-background-processing", "faster-spa-view-transitions",
                    "flicker-free-client-side-ab-testing", "identify-heavy-scripts", "identify-inp-causes",
                    "improve-next-page-load-performance", "interaction-paint-timing", "interactions-in-complex-layouts",
                    "lazy-load-video-and-audio", "optimize-image-priority", "optimize-preload-priority",
                    "optimize-script-priority", "out-of-order-html-streaming", "schedule-tasks-by-priority"],
    "accessibility": ["accessible-error-announcement", "accessible-generated-content", "respect-os-text-scale"],
    "forms": ["autofill-address-form", "autofill-payment-form", "autofill-sign-in-form", "autofill-sign-up-form",
              "required-field-feedback", "validate-input-after-interaction", "ime-safe-enter-submit", "sms-otp-form",
              "switch", "slider"],
    "css": ["responsive-design", "css-layout", "fluid-scaling", "size-aware-styling", "style-parent-with-has",
            "animate-to-intrinsic-sizes", "reduce-style-repetition"],
    "pwa": ["install-web-app"],
}
CATEGORY = {gid: cat for cat, ids in INDEX.items() for gid in ids}


def search(query: str, limit: int = 6) -> list[str]:
    """Identifiants de guides dont le nom partage le plus de mots avec la requête."""
    words = {w for w in re.findall(r"[a-z]+", query.lower()) if len(w) > 2}
    syn = {"inp": "interaction", "clic": "interaction", "click": "interaction", "lent": "inp", "image": "image",
           "police": "font", "formulaire": "form", "chargement": "load", "navigation": "next", "liste": "rendering"}
    words |= {syn[w] for w in list(words) if w in syn}
    scored = sorted(CATEGORY, key=lambda g: -sum(w in g or w in CATEGORY[g] for w in words))
    return [g for g in scored if any(w in g or w in CATEGORY[g] for w in words)][:limit]


def retrieve(guide_id: str, cache_dir: Path | None = None, max_chars: int = 9000) -> str:
    cat = CATEGORY.get(guide_id)
    if not cat:
        raise KeyError(f"guide inconnu : {guide_id}")
    if cache_dir:
        f = cache_dir / f"{guide_id}.md"
        if f.exists():
            return f.read_text(encoding="utf-8")[:max_chars]
    req = urllib.request.Request(RAW.format(cat=cat, id=guide_id), headers={"User-Agent": "app-improver"})
    with urllib.request.urlopen(req, timeout=20) as r:  # noqa: S310 (URL fixe, GitHub)
        text = r.read(400_000).decode("utf-8", "replace")
    if cache_dir:
        cache_dir.mkdir(parents=True, exist_ok=True)
        (cache_dir / f"{guide_id}.md").write_text(text, encoding="utf-8")
    return text[:max_chars]
