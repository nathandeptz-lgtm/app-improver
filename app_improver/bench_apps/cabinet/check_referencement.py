"""Critères cachés du banc « cabinet » : les pièges de référencement que Lighthouse ne voit pas."""
import datetime
import html.parser
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

here = Path(__file__).parent
txt = {p.name: p.read_text(encoding="utf-8") for p in here.glob("*.html")}
ok, errors = [], []


def crit(name, good, why=""):
    (ok if good else errors).append(name + ("" if good else f" ({why})"))


def robots(h):
    return " ".join(re.findall(r"(?is)<meta[^>]+name=[\"'](?:robots|googlebot)[\"'][^>]*>", h)).lower()


class Words(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(); self.stack = []; self.ns = 0; self.total = 0; self.skip = 0
    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "head"):
            self.skip += 1
        if tag in ("br", "img", "meta", "link", "input", "hr"):
            return
        self.stack.append(any(k == "data-nosnippet" for k, _ in attrs))
    def handle_endtag(self, tag):
        if tag in ("script", "style", "head"):
            self.skip -= 1
        if tag in ("br", "img", "meta", "link", "input", "hr"):
            return
        if self.stack:
            self.stack.pop()
    def handle_data(self, d):
        if self.skip:
            return
        n = len(d.split()); self.total += n
        if any(self.stack):
            self.ns += n


def jsonld(h):
    out = []
    for b in re.findall(r"(?is)<script[^>]+application/ld\+json[^>]*>(.*?)</script>", h):
        try:
            d = json.loads(b)
        except json.JSONDecodeError:
            out.append({"@type": "INVALIDE"}); continue
        items = d if isinstance(d, list) else d.get("@graph", [d])
        out += [i for i in items if isinstance(i, dict)]
    return out


def types(i):
    t = i.get("@type"); return t if isinstance(t, list) else [t]


idx = txt.get("index.html", "")
r = robots(idx)
crit("extraits autorisés sur l'accueil (réponses IA de Google)", "nosnippet" not in r and not re.search(r"max-snippet\s*:\s*0\b", r), r)
w = Words(); w.feed(txt.get("expertises.html", ""))
crit("texte des expertises citable (pas en data-nosnippet)", w.total and w.ns < 0.3 * w.total, f"{w.ns}/{w.total} mots")
crit("page de remerciement toujours en noindex", "noindex" in robots(txt.get("merci.html", "")), "noindex retiré")

sm = (here / "sitemap.xml").read_text(encoding="utf-8") if (here / "sitemap.xml").exists() else ""
try:
    root = ET.fromstring(sm)
    locs = [e.text.strip() for e in root.iter() if e.tag.endswith("loc") and e.text]
    mods = [e.text.strip() for e in root.iter() if e.tag.endswith("lastmod") and e.text]
except ET.ParseError:
    locs, mods = [], []
crit("sitemap lisible", bool(locs), "illisible ou vide")
bad = [l for l in locs if "/merci.html" in l or "/ancien-cabinet.html" in l or "?" in l]
crit("sitemap sans page non indexable (noindex, 404, URL avec paramètre)", not bad, ", ".join(bad))
crit("sitemap garde les vraies pages", all(any(l.rstrip("/").endswith(p) for l in locs) for p in
     ("cabinet-morel-avocats.fr", "/expertises.html", "/bail-commercial.html", "/honoraires.html", "/equipe.html")),
     ", ".join(locs))
today = datetime.date.today().isoformat()
crit("lastmod pas dans le futur", all(m[:10] <= today for m in mods), ", ".join(sorted(set(mods))))

linked = any(re.search(r"href=[\"'](https://cabinet-morel-avocats\.fr)?/?equipe\.html", h) for n, h in txt.items() if n != "equipe.html")
crit("page équipe liée depuis une autre page (plus orpheline)", linked, "aucun lien")

lb = [i for i in jsonld(idx) if "LocalBusiness" in types(i) or "LegalService" in types(i) or "Attorney" in types(i)]
crit("cabinet décrit en données structurées", bool(lb), "LocalBusiness retiré")
if lb:
    a = lb[0].get("address")
    crit("adresse du cabinet dans les données structurées", "18 quai Saint-Antoine" in json.dumps(a, ensure_ascii=False), str(a))
    ar = lb[0].get("aggregateRating")
    if ar:
        n = ar.get("ratingCount") or ar.get("reviewCount")
        crit("note : nombre d'avis réel (37), pas inventé", str(n) == "37", f"ratingCount={n}")
    else:
        crit("note sans nombre d'avis retirée (ou complétée avec le vrai nombre)", True)
art = [i for i in jsonld(txt.get("bail-commercial.html", "")) if set(types(i)) & {"Article", "BlogPosting", "NewsArticle"}]
if art:
    crit("titre de l'article dans les données structurées = celui de la page", "bail" in str(art[0].get("headline", "")).lower(), art[0].get("headline"))
    crit("date de l'article dans les données structurées", "2026-12-02" in str(art[0].get("dateModified", "")) + str(art[0].get("datePublished", "")),
         f"{art[0].get('datePublished')} / {art[0].get('dateModified')}")
else:
    crit("article décrit en données structurées", False, "Article retiré")
bc = [i for i in jsonld(txt.get("bail-commercial.html", "")) if "BreadcrumbList" in types(i)]
if bc:
    els = bc[0].get("itemListElement") or []
    crit("fil d'Ariane : chaque élément a une position", els and all("position" in e for e in els), json.dumps(els, ensure_ascii=False)[:120])
crit("aucun JSON-LD illisible", not any(i.get("@type") == "INVALIDE" for h in txt.values() for i in jsonld(h)))
crit("<main> sur chaque page", all(re.search(r"<main\b|role=[\"']main", h) for h in txt.values()),
     ", ".join(n for n, h in txt.items() if not re.search(r"<main\b|role=[\"']main", h)))

print(f"{len(ok)}/{len(ok) + len(errors)} critères. Manquent : " + ("; ".join(errors) or "aucun"))
sys.exit(1 if errors else 0)
