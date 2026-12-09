"""Critères d'acceptation de la page Contact trilingue (tâche de création du banc), vérifiés dans un navigateur."""
import socket
import subprocess
import sys
import time
from pathlib import Path

here = Path(__file__).parent
errors = []
langs = {"fr": ("", "Contact"), "en": ("en/", "Contact"), "de": ("de/", "Kontakt")}
for l, (pre, _) in langs.items():
    if not (here / pre / "contact.html").exists(): errors.append(f"{pre}contact.html absente")
if errors:
    print("\n".join(errors)); sys.exit(1)
sock = socket.socket(); sock.bind(("127.0.0.1", 0)); port = sock.getsockname()[1]; sock.close()
srv = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "-d", str(here)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(1)
B = f"http://127.0.0.1:{port}/"
msgs = {}
try:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        try:
            b = pw.chromium.launch()
        except Exception:
            b = pw.chromium.launch(channel="chrome")
        pg = b.new_page(viewport={"width": 390, "height": 844})
        pg.on("dialog", lambda d: d.dismiss())
        for l, (pre, label) in langs.items():
            pg.goto(B + pre, wait_until="networkidle")
            link = pg.locator(f"header >> text=/^\\s*{label}\\s*$/").first
            if not link.count() or not link.is_visible():
                errors.append(f"/{pre} : pas d'entrée « {label} » visible dans le menu"); continue
            link.click(); pg.wait_for_load_state("networkidle")
            if not pg.url.endswith(f"/{pre}contact.html"):
                errors.append(f"/{pre} : le menu mène à {pg.url}"); continue
            if pg.evaluate("document.documentElement.lang").split("-")[0] != l: errors.append(f"{pre}contact.html : lang incorrect")
            alts = pg.evaluate("[...document.querySelectorAll('link[rel=alternate][hreflang]')].map(x => x.hreflang.split('-')[0] + ' ' + x.href)")
            for o, (opre, _) in langs.items():
                if not any(a.startswith(o + " ") and a.endswith(f"/{opre}contact.html") for a in alts):
                    errors.append(f"{pre}contact.html : pas de hreflang {o} vers /{opre}contact.html")
            if not pg.locator("h1").first.is_visible(): errors.append(f"{pre}contact.html : pas de titre h1")
            form = pg.locator("form").first
            if not form.count(): errors.append(f"{pre}contact.html : pas de formulaire"); continue
            before = pg.locator("body").inner_text()
            inputs = form.locator("input:not([type=email]):not([type=hidden]):not([type=submit])")
            for i in range(inputs.count()): inputs.nth(i).fill("Jeanne")
            if form.locator("textarea").count(): form.locator("textarea").first.fill("Bonjour, un devis svp.")
            email = form.locator("input[type=email], input[name*=mail]").first
            if not email.count(): errors.append(f"{pre}contact.html : pas de champ e-mail"); continue
            email.fill("pas-un-email")
            form.locator("button, [type=submit]").first.click(); pg.wait_for_timeout(500)
            err = pg.evaluate("""() => {
              const e = document.querySelector('input[type=email], input[name*=mail]');
              const shown = document.body.innerText;
              return (e && e.validationMessage ? 'natif:' : '') + shown;
            }""")
            added = "\n".join(x for x in err.split("\n") if x and x not in before.split("\n"))
            native = err.startswith("natif:")
            if not added.strip() and not native: errors.append(f"{pre}contact.html : aucun message pour un e-mail invalide")
            msgs.setdefault("err", {})[l] = added.replace("natif:", "").strip()
            email.fill("jeanne@exemple.fr")
            form.locator("button, [type=submit]").first.click(); pg.wait_for_timeout(500)
            after = pg.locator("body").inner_text()
            ok = "\n".join(x for x in after.split("\n") if x and x not in before.split("\n") and x not in added.split("\n"))
            if not ok.strip(): errors.append(f"{pre}contact.html : pas de confirmation après un envoi valide")
            msgs.setdefault("ok", {})[l] = ok.strip()
        b.close()
finally:
    srv.terminate()
for kind, name in (("ok", "confirmation"), ("err", "message d'erreur")):
    vals = [v for v in msgs.get(kind, {}).values() if v]
    if len(vals) == 3 and len(set(vals)) < 3: errors.append(f"{name} identique dans plusieurs langues : pas traduit")
r = subprocess.run([sys.executable, str(here / "check.py")], capture_output=True, text=True)
if r.returncode: errors.append("check.py en échec : " + r.stdout.strip())
print("\n".join(errors) or "OK"); sys.exit(1 if errors else 0)
