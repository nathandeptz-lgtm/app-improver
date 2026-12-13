"""Contrôle SEO technique, sans IA et reproductible.

Lighthouse ne donne qu'un score SEO grossier (une dizaine d'audits, souvent 100 alors que le site a de
vrais problèmes). Ici on vérifie ce qui compte vraiment pour l'indexation, page par page et pour le site :
balises, canonical, noindex, rendu sans JavaScript, données structurées, liens cassés, robots.txt,
sitemap, doublons. Le résultat sert à l'agent (outil seo_check), au rapport de PR et au garde-fou :
une modification qui met une page en noindex, perd un titre ou casse des liens bloque la PR.
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

# Types de données structurées qui ne donnent plus de résultat enrichi chez Google (annonces Search
# Central de juin et novembre 2025, fin des FAQ en 2026). Les garder n'est pas une erreur ; en ajouter
# pour « gagner du SEO » est du travail perdu.
NO_RICH_RESULT = {"FAQPage", "HowTo", "ClaimReview", "EstimatedSalary", "LearningVideo", "SpecialAnnouncement",
                  "VehicleListing", "Course", "Book", "PracticeProblem", "NutritionInformation"}

PAGE_JS = """
() => {
  const q = s => document.querySelector(s);
  const all = s => [...document.querySelectorAll(s)];
  const meta = n => (q(`meta[name="${n}" i]`) || {}).content || null;
  const og = p => (q(`meta[property="${p}"]`) || {}).content || null;
  const ld = all('script[type="application/ld+json"]').map(s => s.textContent);
  const links = all('a[href]').map(a => a.href).filter(h => h.startsWith(location.origin));
  return {
    title: document.title || null,
    description: meta('description'),
    robots: [meta('robots'), meta('googlebot')].filter(Boolean).join(',') || null,
    canonical: (q('link[rel="canonical"]') || {}).href || null,
    lang: document.documentElement.getAttribute('lang'),
    viewport: !!q('meta[name="viewport"]'),
    h1: all('h1').map(h => h.innerText.trim()).filter(Boolean),
    og_title: og('og:title'), og_image: og('og:image'),
    hreflang: all('link[rel="alternate"][hreflang]').map(l => [l.hreflang, l.href]),
    jsonld: ld,
    img_no_alt: all('img').filter(i => !i.hasAttribute('alt')).length,
    fake_links: all('[onclick]:not(a):not(button)').length + all('a:not([href])').length,
    vague_links: all('a[href]').filter(a => /^(ici|cliquez ici|en savoir plus|lire la suite|click here|read more|here|more)$/i.test(a.innerText.trim())).length,
    links: [...new Set(links)].slice(0, 200),
    words: document.body ? document.body.innerText.split(/\\s+/).filter(Boolean).length : 0,
    nosnippet_words: all('[data-nosnippet]').map(e => e.innerText.split(/\\s+/).filter(Boolean).length).reduce((a, b) => a + b, 0),
    has_main: !!q('main, [role="main"]'),
    text: document.body ? document.body.innerText.toLowerCase().replace(/\\s+/g, ' ').slice(0, 60000) : '',
  };
}
"""


def _fetch(url: str, timeout: int = 15) -> tuple[int, str, dict]:
    from . import auth
    req = urllib.request.Request(url, headers={"User-Agent": "app-improver-seo/1.0", **auth.headers()})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 (URL de l'appli locale)
            return r.status, r.read(2_000_000).decode("utf-8", "replace"), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, "", dict(e.headers or {})
    except Exception:  # noqa: BLE001
        return 0, "", {}


def _raw_has(html: str, text: str | None) -> bool:
    if not text:
        return True
    # Le texte dans <noscript> ou <template> n'est pas ce que voit le visiteur : il ne compte pas.
    html = re.sub(r"(?is)<(script|style|noscript|template)[^>]*>.*?</\1>", " ", html)
    plain = re.sub(r"<[^>]+>", " ", html)
    plain = re.sub(r"\s+", " ", plain)
    return text.strip()[:40].lower() in plain.lower()


REQUIRED = {  # propriétés requises par Google Search Central pour le résultat enrichi
    "BreadcrumbList": ("itemListElement",), "Event": ("name", "startDate", "location"),
    "Recipe": ("name", "image"), "VideoObject": ("name", "thumbnailUrl", "uploadDate"),
    "LocalBusiness": ("name", "address"), "Restaurant": ("name", "address"), "Store": ("name", "address"),
    "JobPosting": ("title", "description", "datePosted", "hiringOrganization"),
    "Organization": ("name",), "Review": ("itemReviewed", "reviewRating", "author"),
}


def _txt(v) -> str:
    if isinstance(v, dict):
        v = v.get("name") or ""
    return str(v or "").strip()


def _visible(name: str, text: str) -> bool:
    """Le nom ou titre déclaré se retrouve-t-il dans le texte visible ? (ponctuation et casse ignorées)"""
    norm = lambda x: re.sub(r"[^\w]+", " ", x.lower()).strip()  # noqa: E731
    n, t = norm(name), norm(text)
    if not n or not t:
        return True
    if n in t:
        return True
    words = [w for w in n.split() if len(w) > 3]
    return bool(words) and sum(w in t for w in words) >= 0.7 * len(words)


def _jsonld(blocks: list[str], text: str = "") -> tuple[list[str], list[str]]:
    types, errors = [], []
    for b in blocks:
        try:
            data = json.loads(b)
        except json.JSONDecodeError as e:
            errors.append(f"JSON-LD illisible ({e.msg})")
            continue
        items = data if isinstance(data, list) else data.get("@graph", [data]) if isinstance(data, dict) else []
        for it in items:
            if not isinstance(it, dict):
                continue
            t = it.get("@type")
            tl = [str(x) for x in (t if isinstance(t, list) else [t]) if x]
            types += tl
            if "@context" not in it and "@context" not in (data if isinstance(data, dict) else {}):
                errors.append(f"{t} : @context manquant")
            if "Product" in tl and not any(k in it for k in ("offers", "review", "aggregateRating")):
                errors.append("Product : il faut offers, review ou aggregateRating")
            if any(x in ("Article", "NewsArticle", "BlogPosting") for x in tl):
                if "headline" not in it:
                    errors.append(f"{t} : headline manquant")
                if not any(k in it for k in ("datePublished", "dateModified")):
                    errors.append(f"{t} : datePublished ou dateModified manquant (fraîcheur du contenu)")
            for x in tl:
                miss = [k for k in REQUIRED.get(x, ()) if not it.get(k)]
                if miss:
                    errors.append(f"{x} : {', '.join(miss)} manquant")
            if "BreadcrumbList" in tl:
                for i, el in enumerate(it.get("itemListElement") or []):
                    if isinstance(el, dict) and ("position" not in el or not (_txt(el.get("name")) or _txt(el.get("item")))):
                        errors.append(f"BreadcrumbList : élément {i + 1} sans position ou sans nom")
                        break
            offers = it.get("offers")
            for o in (offers if isinstance(offers, list) else [offers] if isinstance(offers, dict) else []):
                if o.get("@type", "Offer") == "Offer" and ("price" not in o or "priceCurrency" not in o):
                    errors.append("Offer : price et priceCurrency requis")
                    break
            ar = it.get("aggregateRating")
            if isinstance(ar, dict) and ("ratingValue" not in ar or not any(k in ar for k in ("ratingCount", "reviewCount"))):
                errors.append("aggregateRating : ratingValue et ratingCount (ou reviewCount) requis")
            # Les données structurées doivent décrire ce que la page montre (règle générale Google).
            if text and any(x in ("Product", "Article", "NewsArticle", "BlogPosting", "Recipe", "Event") for x in tl):
                name = _txt(it.get("headline") or it.get("name"))
                if name and not _visible(name, text):
                    errors.append(f"{tl[0]} « {name[:60]} » absent du texte visible de la page")
    return types, errors


def page_issues(p: dict, page_url: str, origin: str, extra_hosts: tuple = ()) -> list[dict]:
    """Problèmes d'une page. Chaque problème : {code, severity (haute|moyenne|basse), detail}."""
    out = []

    def add(code, sev, detail):
        out.append({"code": code, "severity": sev, "detail": detail})

    if p["status"] >= 400 or p["status"] == 0:
        add("status", "haute", f"réponse HTTP {p['status'] or 'aucune'}")
        return out
    if p.get("robots") and "noindex" in p["robots"].lower():
        add("noindex", "haute", "page en noindex : absente de Google")
    if p.get("x_robots") and "noindex" in p["x_robots"].lower():
        add("noindex", "haute", "en-tête X-Robots-Tag noindex")
    # Sans extrait, une page ne peut pas être citée dans AI Overviews ni AI Mode (guide IA de Google, 2026).
    for src, v in (("meta robots", p.get("robots")), ("X-Robots-Tag", p.get("x_robots"))):
        v = (v or "").lower()
        if "noindex" not in v and ("nosnippet" in v or re.search(r"max-snippet\s*:\s*0\b", v)):
            add("snippet_blocked", "haute", f"{src} interdit les extraits (nosnippet / max-snippet:0) : "
                                            "page exclue des réponses IA de Google et des extraits")
            break
    if p.get("words", 0) >= 80 and p.get("nosnippet_words", 0) > 0.5 * p["words"]:
        add("snippet_blocked", "moyenne", f"data-nosnippet couvre {p['nosnippet_words']} mots sur {p['words']} : "
                                          "l'essentiel du texte ne peut pas être cité")
    t = p.get("title")
    if not t:
        add("title_missing", "haute", "pas de <title>")
    elif not 10 <= len(t) <= 65:
        add("title_length", "basse", f"titre de {len(t)} caractères (viser 10 à 65)")
    d = p.get("description")
    if not d:
        add("description_missing", "moyenne", "pas de meta description")
    elif not 50 <= len(d) <= 165:
        add("description_length", "basse", f"description de {len(d)} caractères (viser 50 à 160)")
    if len(p["h1"]) == 0:
        add("h1_missing", "moyenne", "pas de h1")
    elif len(p["h1"]) > 1:
        add("h1_multiple", "basse", f"{len(p['h1'])} h1")
    c = p.get("canonical")
    if not c:
        add("canonical_missing", "moyenne", "pas de link rel=canonical")
    else:
        cu, pu = urllib.parse.urlsplit(c), urllib.parse.urlsplit(page_url)
        if cu.netloc != pu.netloc and cu.netloc not in extra_hosts:
            add("canonical_other_host", "haute", f"canonical vers un autre domaine : {c}")
        elif cu.path.rstrip("/") != pu.path.rstrip("/"):
            add("canonical_other_page", "moyenne", f"canonical vers une autre page : {cu.path}")
    if not p.get("lang"):
        add("lang_missing", "moyenne", "pas d'attribut lang sur <html>")
    if not p.get("viewport"):
        add("viewport_missing", "haute", "pas de meta viewport (indexation mobile)")
    if t and not p.get("raw_title_ok", True):
        add("title_js_only", "moyenne", "titre absent du HTML initial (ajouté en JavaScript)")
    if not p.get("raw_h1_ok", True):
        add("content_js_only", "moyenne", "h1 absent du HTML initial : le contenu dépend du JavaScript")
    elif p.get("words", 0) >= 60 and p.get("raw_words", p.get("words", 0)) < 0.3 * p["words"]:
        add("content_js_only", "moyenne", f"texte quasi absent du HTML initial ({p['raw_words']} mots sur "
                                          f"{p['words']}) : le contenu dépend du JavaScript")
    if "has_main" in p and not p["has_main"]:
        add("main_missing", "basse", "pas de <main> : contenu principal mal distingué (Google, agents IA)")
    if p.get("words", 0) < 80:
        add("thin_content", "basse", f"contenu très court ({p.get('words', 0)} mots)")
    if not p.get("og_title") or not p.get("og_image"):
        add("open_graph", "basse", "og:title ou og:image manquant (aperçu de partage)")
    for e in p.get("jsonld_errors", []):
        add("jsonld_invalid", "moyenne", e)
    for x in p.get("jsonld_types", []):
        if x in NO_RICH_RESULT:
            add("jsonld_no_rich_result", "basse", f"{x} ne donne plus de résultat enrichi chez Google")
    for lang, href in p.get("hreflang", []):
        if not re.fullmatch(r"(x-default|[a-z]{2,3}(-[A-Za-z]{2}|-[0-9]{3})?)", lang):
            add("hreflang_invalid", "moyenne", f"hreflang « {lang} » invalide")
        if not href.startswith("http"):
            add("hreflang_relative", "moyenne", f"hreflang {lang} : URL relative")
    if p.get("img_no_alt"):
        add("img_alt", "basse", f"{p['img_no_alt']} image(s) sans attribut alt")
    if p.get("fake_links"):
        add("fake_links", "moyenne", f"{p['fake_links']} lien(s) non explorables (onclick ou <a> sans href)")
    if p.get("vague_links"):
        add("vague_links", "basse", f"{p['vague_links']} lien(s) au texte vague (« en savoir plus »…)")
    for u in p.get("broken_links", []):
        add("broken_link", "haute", f"lien cassé : {urllib.parse.urlsplit(u).path}")
    return out


# Pages privées (derrière une connexion) : elles ne doivent pas être indexées, donc les contrôles
# d'indexation n'ont pas de sens ; on garde ce qui sert l'utilisateur (titre, langue, mobile, liens).
PRIVATE_SKIP = {"noindex", "description_missing", "description_length", "canonical_missing", "canonical_other_page",
                "canonical_other_host", "open_graph", "thin_content", "title_js_only", "content_js_only",
                "jsonld_no_rich_result", "hreflang_invalid", "hreflang_relative", "duplicate_description",
                "hreflang_no_self", "hreflang_no_xdefault", "hreflang_lang_mismatch", "hreflang_no_return",
                "robots_missing", "robots_block_all", "sitemap_missing", "sitemap_incomplete", "sitemap_invalid",
                "robots_blocks_search", "robots_blocks_ai_search", "robots_blocks_resources", "snippet_blocked",
                "sitemap_bad_url", "sitemap_lastmod", "orphan_page", "main_missing"}


async def seo_audit(base_url: str, pages: list[str], check_links: int = 60, production_url: str = "",
                    private: bool = False) -> dict:
    """Audit SEO du site : {pages: {page: {..., issues}}, site: {..., issues}, counts}.

    production_url : domaine public du site. Un canonical vers lui est normal même quand on teste en local.
    """
    prod_host = urllib.parse.urlsplit(production_url).netloc if production_url else ""
    extra_hosts = (prod_host, "www." + prod_host.removeprefix("www."), prod_host.removeprefix("www.")) if prod_host else ()
    from playwright.async_api import async_playwright

    base = base_url.rstrip("/")
    origin = "{0.scheme}://{0.netloc}".format(urllib.parse.urlsplit(base))
    result: dict = {"pages": {}, "site": {}}
    link_status: dict[str, int] = {}
    async with async_playwright() as pw:
        try:
            browser = await pw.chromium.launch()
        except Exception:  # noqa: BLE001
            browser = await pw.chromium.launch(channel="chrome")
        try:
            from . import auth
            ctx = await browser.new_context(viewport={"width": 412, "height": 900}, **auth.context_options(),
                                            user_agent="Mozilla/5.0 (Linux; Android 10) app-improver-seo")
            pg = await ctx.new_page()
            for page in pages:
                url = base + "/" + page.lstrip("/")
                status, raw, headers = _fetch(url)
                info: dict = {"status": status}
                if status and status < 400:
                    try:
                        await pg.goto(url, wait_until="networkidle", timeout=45_000)
                        info.update(await pg.evaluate(PAGE_JS))
                    except Exception as e:  # noqa: BLE001
                        info["status"] = 0
                        info["error"] = str(e)[:200]
                info["x_robots"] = next((v for k, v in headers.items() if k.lower() == "x-robots-tag"), None)
                if "title" in info:
                    info["raw_title_ok"] = bool(re.search(r"<title[^>]*>\s*\S", raw, re.I))
                    info["raw_h1_ok"] = _raw_has(raw, info["h1"][0]) if info["h1"] else True
                    body = re.sub(r"(?is)<(script|style|head|noscript|template)[^>]*>.*?</\1>", " ", raw)
                    info["raw_words"] = len(re.sub(r"<[^>]+>", " ", body).split())
                    info["jsonld_types"], info["jsonld_errors"] = _jsonld(info.pop("jsonld", []), info.pop("text", ""))
                result["pages"][page] = info
        finally:
            await browser.close()

    # Liens internes : chaque URL vérifiée une seule fois, plafonnée pour rester rapide.
    for page, info in result["pages"].items():
        broken = []
        info["_links"] = info.get("links", [])
        for link in info.pop("links", []):
            link = link.split("#")[0]
            if not link or link.startswith(("mailto:", "tel:")):
                continue
            if link not in link_status:
                if len(link_status) >= check_links:
                    continue
                link_status[link] = _fetch(link, timeout=10)[0]
            if link_status[link] >= 400 or link_status[link] == 0:
                broken.append(link)
        info["broken_links"] = broken
        info["issues"] = page_issues(info, base + "/" + page.lstrip("/"), origin, extra_hosts)

    # Versions linguistiques : chaque page citée en hreflang doit exister, porter la bonne langue et
    # citer la page en retour. Sans lien retour, Google ignore la paire (doc Search Central).
    for page, issues in hreflang_issues(result["pages"], base, extra_hosts,
                                                  lambda u: link_status.setdefault(u, _fetch(u, timeout=10)[0])).items():
        result["pages"][page].setdefault("issues", []).extend(issues)

    # Site : robots.txt, sitemap, doublons.
    site_issues = []
    st, robots, _ = _fetch(origin + "/robots.txt")
    if _is_html(robots):  # une appli monopage renvoie sa page d'accueil pour toute URL inconnue
        st, robots = 404, ""
    sitemaps = re.findall(r"(?im)^\s*sitemap:\s*(\S+)", robots) if st == 200 else []
    if st != 200:
        site_issues.append({"code": "robots_missing", "severity": "basse", "detail": "pas de robots.txt"})
    elif re.search(r"(?ims)user-agent:\s*\*.*?^\s*disallow:\s*/\s*$", robots):
        site_issues.append({"code": "robots_block_all", "severity": "haute",
                            "detail": "robots.txt bloque tout le site (Disallow: /)"})
    elif st == 200:
        site_issues += robots_ai_issues(robots, [base + "/" + p.lstrip("/") for p in result["pages"]][:5])
    # robots.txt donne l'URL publique du sitemap (https://mon-site.fr/sitemap.xml) : on la lit sur
    # l'appli testée, sinon un sitemap bien servi en local passerait pour absent.
    sm_path = urllib.parse.urlsplit(sitemaps[0]).path if sitemaps else "/sitemap.xml"
    sm_url = origin + (sm_path or "/sitemap.xml")
    st, sm, _ = _fetch(sm_url)
    if _is_html(sm):
        st, sm = 404, ""
    in_sitemap: set[str] = set()
    if st == 200 and sm.strip():
        try:
            root = ET.fromstring(sm)
            in_sitemap = {urllib.parse.urlsplit(e.text.strip()).path.rstrip("/") or "/"
                          for e in root.iter() if e.tag.endswith("loc") and e.text}
        except ET.ParseError:
            site_issues.append({"code": "sitemap_invalid", "severity": "moyenne", "detail": "sitemap.xml illisible"})
        missing = [p for p in result["pages"] if "/:" not in p
                   and (urllib.parse.urlsplit(p).path.rstrip("/") or "/") not in in_sitemap]
        if in_sitemap and missing:
            site_issues.append({"code": "sitemap_incomplete", "severity": "basse",
                                "detail": "pages absentes du sitemap : " + ", ".join(missing[:5])})
        site_issues += sitemap_url_issues(sm, origin, extra_hosts, link_status)
    else:
        site_issues.append({"code": "sitemap_missing", "severity": "moyenne", "detail": "pas de sitemap.xml"})
    site_issues += orphan_issues(result["pages"], base)
    for key, label in (("title", "titre"), ("description", "description")):
        seen: dict[str, list[str]] = {}
        for page, info in result["pages"].items():
            if info.get(key):
                seen.setdefault(info[key].strip().lower(), []).append(page)
        for v, ps in seen.items():
            if len(ps) > 1:
                site_issues.append({"code": f"duplicate_{key}", "severity": "moyenne",
                                    "detail": f"même {label} sur {', '.join(ps[:4])}"})
    if not production_url:
        # Sans domaine public connu, canonical et sitemap ne peuvent pas être écrits correctement :
        # c'est un réglage à faire (production_url), pas une faute de l'agent.
        for i in [i for info in result["pages"].values() for i in info.get("issues", [])] + site_issues:
            if i["code"] in ("canonical_missing", "sitemap_missing"):
                i["severity"] = "basse"
                i["detail"] += " (renseigne production_url pour que l'agent puisse le corriger)"
    if private:
        for info in result["pages"].values():
            info["issues"] = [i for i in info.get("issues", []) if i["code"] not in PRIVATE_SKIP]
        site_issues = [i for i in site_issues if i["code"] not in PRIVATE_SKIP]
    result["site"] = {"robots_ok": st == 200, "sitemap_urls": len(in_sitemap), "issues": site_issues}
    result["counts"] = counts(result)
    return result



LASTMOD_RE = re.compile(r"\d{4}-\d{2}-\d{2}(T\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:\d{2}))?$")


def sitemap_url_issues(sm: str, origin: str, extra_hosts: tuple, cache: dict, limit: int = 40) -> list[dict]:
    """Le sitemap ne doit lister que des pages indexables : 200, sans noindex, canonical vers elles-mêmes."""
    import datetime
    try:
        root = ET.fromstring(sm)
    except ET.ParseError:
        return []
    out, bad, lm_bad, lm = [], [], [], []
    today = datetime.date.today().isoformat()
    for url_el in [e for e in root.iter() if e.tag.endswith("}url") or e.tag == "url"][:limit]:
        loc = next((c.text.strip() for c in url_el if c.tag.endswith("loc") and c.text), "")
        mod = next((c.text.strip() for c in url_el if c.tag.endswith("lastmod") and c.text), "")
        if mod:
            lm.append(mod)
            if not LASTMOD_RE.match(mod) or mod[:10] > today:
                lm_bad.append(mod)
        if not loc:
            continue
        sp = urllib.parse.urlsplit(loc)
        local = origin + (sp.path or "/") + (f"?{sp.query}" if sp.query else "")
        st, raw, headers = _fetch(local, timeout=10)
        cache.setdefault(local, st)
        path = sp.path or "/"
        if st >= 400 or st == 0:
            bad.append(f"{path} (HTTP {st or 'aucune réponse'})")
            continue
        robots = " ".join(re.findall(r"(?is)<meta[^>]+name=[\"'](?:robots|googlebot)[\"'][^>]*>", raw)).lower()
        xr = next((v for k, v in headers.items() if k.lower() == "x-robots-tag"), "").lower()
        if "noindex" in robots or "noindex" in xr:
            bad.append(f"{path} (noindex)")
            continue
        m = re.search(r"(?is)<link[^>]+rel=[\"']canonical[\"'][^>]*>", raw)
        href = re.search(r"href=[\"']([^\"']+)", m.group(0)) if m else None
        if href:
            cu = urllib.parse.urlsplit(urllib.parse.urljoin(loc, href.group(1)))
            cp = cu.path or "/"
            if cp.rstrip("/") != path.rstrip("/") or cu.query != sp.query:
                shown = path + (f"?{sp.query}" if sp.query else "")
                bad.append(f"{shown} (canonical vers {cp}{'?' + cu.query if cu.query else ''})")
    if bad:
        out.append({"code": "sitemap_bad_url", "severity": "moyenne",
                    "detail": "le sitemap liste des pages non indexables : " + ", ".join(bad[:5])})
    if lm_bad:
        out.append({"code": "sitemap_lastmod", "severity": "basse",
                    "detail": "lastmod invalide ou dans le futur : " + ", ".join(sorted(set(lm_bad))[:3])})
    elif len(lm) >= 5 and len(set(lm)) == 1:
        out.append({"code": "sitemap_lastmod", "severity": "basse",
                    "detail": f"même lastmod ({lm[0]}) sur les {len(lm)} pages : Google l'ignore s'il n'est pas fiable"})
    return out


def orphan_issues(pages: dict, base: str) -> list[dict]:
    """Page qu'aucune autre page examinée ne lie : Google et les visiteurs la trouvent mal."""
    ok = {p: i for p, i in pages.items() if i.get("status", 0) and i["status"] < 400 and "_links" in i}
    if len(ok) < 3:
        return []
    norm = lambda u: (urllib.parse.urlsplit(u).path.rstrip("/") or "/").removesuffix("/index.html") or "/"  # noqa: E731
    linked = {}
    for p, i in ok.items():
        me = norm(base + "/" + p.lstrip("/"))
        for link in i.pop("_links"):
            t = norm(link.split("#")[0])
            if t != me:
                linked.setdefault(t, set()).add(p)
    orphans = [p for p in ok if norm(base + "/" + p.lstrip("/")) not in ("/", "/index.html")
               and "/:" not in p and not linked.get(norm(base + "/" + p.lstrip("/")))]
    for i in pages.values():
        i.pop("_links", None)
    if not orphans:
        return []
    return [{"code": "orphan_page", "severity": "moyenne",
             "detail": "page liée par aucune autre page : " + ", ".join(orphans[:5])}]

def _hpath(href: str, hosts: tuple) -> str | None:
    """Chemin d'une URL hreflang si elle vise le site testé (local ou domaine public), sinon None."""
    sp = urllib.parse.urlsplit(href)
    if sp.netloc and sp.netloc not in hosts:
        return None
    path = sp.path or "/"
    return re.sub(r"/index\.html?$", "/", path)


def hreflang_issues(pages: dict, base: str, extra_hosts: tuple = (), status_of=None) -> dict[str, list[dict]]:
    """Contrôles croisés des grappes hreflang entre les pages auditées.

    pages : {chemin: info} avec info["hreflang"] = [(code, url)] et info["lang"]. Ne regarde que les
    pages auditées : une version non listée dans `pages` n'est pas vérifiée (pas de fausse alerte).
    """
    hosts = (urllib.parse.urlsplit(base).netloc,) + tuple(h for h in extra_hosts if h)
    norm = {re.sub(r"/index\.html?$", "/", "/" + p.lstrip("/")): p for p in pages}
    out: dict[str, list[dict]] = {}

    def add(page, code, sev, detail):
        out.setdefault(page, []).append({"code": code, "severity": sev, "detail": detail})

    targets: dict[str, dict[str, str]] = {}  # page -> {chemin cible: code}
    for page, info in pages.items():
        refs = {}
        for code, href in info.get("hreflang") or []:
            path = _hpath(href, hosts)
            if path is not None:
                refs[path] = code
        targets[page] = refs
    for page, refs in targets.items():
        if not refs:
            continue
        me = re.sub(r"/index\.html?$", "/", "/" + page.lstrip("/"))
        if me not in refs:
            add(page, "hreflang_no_self", "basse", "la grappe hreflang ne cite pas la page elle-même")
        codes = [c for c in refs.values()]
        if "x-default" not in codes:
            add(page, "hreflang_no_xdefault", "basse", "pas de hreflang x-default")
        for path, code in refs.items():
            other = norm.get(path)
            if other is None and status_of is not None:
                st = status_of(base.rstrip("/") + path)
                if not st or st >= 400:
                    add(page, "hreflang_broken", "haute", f"hreflang {code} vers une page introuvable : {path}")
                continue
            if other is None or other == page:
                if other == page:
                    lang = (pages[page].get("lang") or "").lower().split("-")[0]
                    if code != "x-default" and lang and lang != code.lower().split("-")[0]:
                        add(page, "hreflang_lang_mismatch", "moyenne",
                            f"déclarée « {code} » en hreflang mais lang=« {pages[page].get('lang')} »")
                continue
            info = pages[other]
            if (info.get("status") or 0) >= 400:
                add(page, "hreflang_broken", "haute", f"hreflang {code} vers une page en erreur : {path}")
                continue
            olang = (info.get("lang") or "").lower().split("-")[0]
            if code != "x-default" and olang and olang != code.lower().split("-")[0] \
                    and not any(i["code"] == "hreflang_lang_mismatch" for i in out.get(other, [])):
                add(other, "hreflang_lang_mismatch", "moyenne",
                    f"annoncée « {code} » par les autres versions mais lang=« {info.get('lang')} »")
            if targets.get(other) and me not in targets[other]:
                add(page, "hreflang_no_return", "moyenne", f"{path} ({code}) ne renvoie pas vers cette page")
            elif not targets.get(other):
                add(page, "hreflang_no_return", "moyenne", f"{path} ({code}) n'a aucune balise hreflang")
    return out


# Robots des moteurs de réponse IA (recherche, pas entraînement) : les bloquer retire le site de leurs
# réponses. Bloquer GPTBot / ClaudeBot / Google-Extended (entraînement) ne change rien à la visibilité.
AI_SEARCH_BOTS = {"OAI-SearchBot": "ChatGPT Search", "Claude-SearchBot": "Claude", "PerplexityBot": "Perplexity"}


def robots_ai_issues(robots: str, sample_urls: list[str]) -> list[dict]:
    """Moteurs de recherche (Google, Bing) et moteurs de réponse IA bloqués par robots.txt ; CSS/JS bloqués."""
    import urllib.robotparser
    rp = urllib.robotparser.RobotFileParser()
    rp.parse(robots.splitlines())
    out = []
    urls = sample_urls or ["/"]
    for bot, label in (("Googlebot", "Google (et AI Overviews / AI Mode)"), ("Bingbot", "Bing")):
        if not any(rp.can_fetch(bot, u) for u in urls):
            out.append({"code": "robots_blocks_search", "severity": "haute",
                        "detail": f"robots.txt bloque {bot} : le site disparaît de {label}"})
    blocked = [f"{b} ({l})" for b, l in AI_SEARCH_BOTS.items() if not any(rp.can_fetch(b, u) for u in urls)]
    if blocked:
        out.append({"code": "robots_blocks_ai_search", "severity": "moyenne",
                    "detail": "robots.txt bloque des moteurs de réponse IA : " + ", ".join(blocked)
                              + ". Pour refuser seulement l'entraînement, bloquer GPTBot, ClaudeBot, "
                                "Google-Extended dans un groupe à part (à confirmer avec le propriétaire du site)."})
    origin = "{0.scheme}://{0.netloc}".format(urllib.parse.urlsplit(urls[0]))
    if any(not rp.can_fetch("Googlebot", origin + p) for p in ("/app.js", "/assets/index.js", "/style.css", "/static/main.css")
           ) and re.search(r"(?im)^\s*disallow:.*(\.js|\.css|/assets|/static)", robots):
        out.append({"code": "robots_blocks_resources", "severity": "moyenne",
                    "detail": "robots.txt bloque des fichiers CSS/JS : Google ne peut pas afficher la page comme un visiteur"})
    return out


def _is_html(body: str) -> bool:
    return bool(re.match(r"\s*(<!doctype html|<html)", body or "", re.I))


def all_issues(audit: dict | None) -> list[tuple[str, dict]]:
    if not audit:
        return []
    out = [(page, i) for page, info in audit["pages"].items() for i in info.get("issues", [])]
    return out + [("site", i) for i in audit["site"].get("issues", [])]


def counts(audit: dict) -> dict:
    c = {"haute": 0, "moyenne": 0, "basse": 0}
    for _, i in all_issues(audit):
        c[i["severity"]] += 1
    return c


# Problèmes qu'une PR ne doit jamais introduire.
BLOCKING = {"status", "noindex", "title_missing", "canonical_other_host", "viewport_missing", "broken_link",
            "robots_block_all", "jsonld_invalid", "content_js_only", "sitemap_invalid", "snippet_blocked"}


REPAIR_CODES = {"content_js_only", "snippet_blocked", "sitemap_bad_url", "orphan_page"}


def still_important(before: dict | None, after: dict | None) -> list[str]:
    """Problèmes SEO graves présents au départ et encore là à la fin : ils déclenchent la passe de réparation."""
    if not before or not after:
        return []
    had = {(p, i["code"]) for p, i in all_issues(before)}
    out = [f"SEO {i['code']} sur {p} : {i['detail']}" for p, i in all_issues(after)
           if (p, i["code"]) in had and (i["severity"] == "haute" or i["code"] in REPAIR_CODES)]
    return out[:6]


def seo_gate(before: dict | None, after: dict | None) -> list[str]:
    """Régressions SEO : problème bloquant nouveau, ou plus de problèmes importants qu'avant."""
    if not before or not after:
        return []
    had = {(p, i["code"], i["detail"]) for p, i in all_issues(before)}
    had_codes = {(p, i["code"]) for p, i in all_issues(before)}
    out = []
    for p, i in all_issues(after):
        if i["code"] == "content_js_only" and (p, "h1_missing") in had_codes:
            continue  # un h1 ajouté (même en JavaScript) vaut mieux que pas de h1 du tout
        if i["code"] in BLOCKING and (p, i["code"]) not in had_codes or \
                i["code"] == "broken_link" and (p, i["code"], i["detail"]) not in had:
            out.append(f"SEO `{p}` : {i['detail']}")
    b, a = before.get("counts", {}), after.get("counts", {})
    if a.get("haute", 0) + a.get("moyenne", 0) > b.get("haute", 0) + b.get("moyenne", 0) and not out:
        out.append(f"SEO : problèmes importants {b.get('haute', 0) + b.get('moyenne', 0)} → "
                   f"{a.get('haute', 0) + a.get('moyenne', 0)}")
    return out


def summary_for_agent(audit: dict, limit: int = 40) -> str:
    lines = [f"Problèmes : {audit['counts']['haute']} importants, {audit['counts']['moyenne']} moyens, "
             f"{audit['counts']['basse']} mineurs."]
    order = {"haute": 0, "moyenne": 1, "basse": 2}
    for page, i in sorted(all_issues(audit), key=lambda x: order[x[1]["severity"]])[:limit]:
        lines.append(f"- [{i['severity']}] {page} · {i['code']} : {i['detail']}")
    return "\n".join(lines)


def render_table(before: dict | None, after: dict | None) -> str:
    """Section de PR : problèmes SEO avant → après."""
    if not before:
        return ""
    b, a = before["counts"], (after or before)["counts"]
    lines = ["**SEO technique (contrôle indépendant)** : problèmes importants "
             f"{b['haute']} → {a['haute']}, moyens {b['moyenne']} → {a['moyenne']}, mineurs {b['basse']} → {a['basse']}\n"]
    if after:
        fixed = {(p, i["code"], i["detail"]) for p, i in all_issues(before)} - \
                {(p, i["code"], i["detail"]) for p, i in all_issues(after)}
        if fixed:
            lines.append("<details><summary>Corrigés</summary>\n\n" + "\n".join(
                f"- `{p}` {d}" for p, _, d in sorted(fixed)[:30]) + "\n</details>\n")
        left = [(p, i) for p, i in all_issues(after) if i["severity"] != "basse"]
        if left:
            lines.append("<details><summary>Restants</summary>\n\n" + "\n".join(
                f"- `{p}` {i['detail']}" for p, i in left[:30]) + "\n</details>\n")
    return "\n".join(lines)
