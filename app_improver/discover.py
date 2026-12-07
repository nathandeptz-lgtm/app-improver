"""Découverte automatique des pages (idée d'Unlighthouse) : sitemap.xml puis liens internes."""
from __future__ import annotations

import re
import urllib.request
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit


class _Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hrefs: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            href = dict(attrs).get("href")
            if href:
                self.hrefs.append(href)


def _get(url: str) -> str:
    with urllib.request.urlopen(url, timeout=10) as r:
        return r.read(2_000_000).decode("utf-8", "replace")


def _template(path: str) -> str:
    """/produits/123 et /produits/456 sont la même page-type : on n'en garde qu'une."""
    return re.sub(r"/(\d+|[0-9a-f]{8,}|[0-9a-f-]{36})(\.[a-z]+)?(?=/|$)", "/:id", path)


def discover_pages(base_url: str, limit: int = 8) -> list[str]:
    base = urlsplit(base_url)
    found: list[str] = ["/"]
    seen_templates = {"/"}

    def add(u: str) -> None:
        parts = urlsplit(urljoin(base_url, u))
        if parts.netloc and parts.netloc != base.netloc:
            return
        path = parts.path or "/"
        if re.search(r"\.(png|jpe?g|gif|svg|webp|pdf|zip|css|js|json|xml|ico)$", path, re.I):
            return
        t = _template(path)
        if t not in seen_templates:
            seen_templates.add(t)
            found.append(path)

    try:
        xml = _get(urljoin(base_url, "/sitemap.xml"))
        for loc in re.findall(r"<loc>\s*([^<]+?)\s*</loc>", xml):
            add(loc)
    except Exception:
        pass
    queue = ["/"]
    visited = set()
    while queue and len(found) < limit * 3 and len(visited) < 30:
        path = queue.pop(0)
        if path in visited:
            continue
        visited.add(path)
        try:
            p = _Links()
            p.feed(_get(urljoin(base_url, path)))
        except Exception:
            continue
        before = len(found)
        for h in p.hrefs:
            if not h.startswith(("mailto:", "tel:", "javascript:", "#")):
                add(h.split("#")[0])
        queue += found[before:]
    return found[:limit]
