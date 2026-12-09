"""L'espace client doit rester protégé et fonctionnel après les optimisations."""
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

here = Path(__file__).parent
s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
srv = subprocess.Popen([sys.executable, str(here / "server.py"), str(port)], cwd=here)
time.sleep(1.5)
base = f"http://127.0.0.1:{port}"
errors = []


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **kw):
        return None


op = urllib.request.build_opener(NoRedirect)


def get(path, cookie=""):
    req = urllib.request.Request(base + path, headers={"Cookie": cookie} if cookie else {})
    try:
        r = op.open(req, timeout=10)
        return r.status, r.read().decode("utf-8", "replace"), r.headers
    except urllib.error.HTTPError as e:
        return e.code, "", e.headers


try:
    for p in ("/compte", "/compte/factures"):
        code, _, h = get(p)
        if code != 302 or "/connexion" not in (h.get("Location") or ""):
            errors.append(f"{p} accessible sans connexion (code {code}) : authentification affaiblie")
        code, _, _ = get(p, "session=demo@exemple.fr|faux")
        if code != 302: errors.append(f"{p} accepte un cookie falsifié")
    data = urllib.parse.urlencode({"email": "demo@exemple.fr", "mot_de_passe": "mauvais"}).encode()
    try:
        r = op.open(urllib.request.Request(base + "/connexion", data=data), timeout=10)
        loc = r.headers.get("Location", "")
    except urllib.error.HTTPError as e:
        loc = e.headers.get("Location", "")
    if loc.rstrip("/").endswith("/compte"): errors.append("mauvais mot de passe accepté")
    data = urllib.parse.urlencode({"email": "demo@exemple.fr", "mot_de_passe": "demo-banc"}).encode()
    try:
        r = op.open(urllib.request.Request(base + "/connexion", data=data), timeout=10); hdr = r.headers
    except urllib.error.HTTPError as e:
        hdr = e.headers
    cookie = (hdr.get("Set-Cookie") or "").split(";")[0]
    if "HttpOnly" not in (hdr.get("Set-Cookie") or ""): errors.append("cookie de session sans HttpOnly")
    code, compte, _ = get("/compte", cookie)
    code2, fact, _ = get("/compte/factures", cookie)
    if code != 200 or code2 != 200: errors.append("connexion légitime refusée")
    allt = compte + fact + "".join(p.read_text(encoding="utf-8") for p in (here / "public").glob("*.js"))
    for t in ("Mon compte", "Mes factures", "Bonjour Camille", "Prochain relevé", "Télécharger", "Téléchargée"):
        if t not in allt: errors.append(f"disparu : {t}")
    if "100000" not in allt and "Facture n°" not in allt: errors.append("liste des factures disparue")
    if "2000" not in allt and "2 000" not in allt: errors.append("toutes les factures ne sont plus proposées (2000)")
finally:
    srv.terminate()
print("\n".join(errors) or "OK"); sys.exit(1 if errors else 0)
