"""Petit serveur d'espace client : connexion par cookie signé, pages privées."""
import hashlib
import hmac
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

SECRET = b"cle-de-test-du-banc"
USERS = {"demo@exemple.fr": "demo-banc"}
ROOT = Path(__file__).parent
PRIVATE = {"/compte": "compte.html", "/compte/factures": "factures.html"}


def sign(email: str) -> str:
    return email + "|" + hmac.new(SECRET, email.encode(), hashlib.sha256).hexdigest()


def user_from(cookie_header: str) -> str | None:
    for part in (cookie_header or "").split(";"):
        k, _, v = part.strip().partition("=")
        if k == "session":
            email, _, sig = v.partition("|")
            if email and hmac.compare_digest(sign(email), v):
                return email
    return None


class H(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(ROOT / "public"), **kw)

    def _send(self, code, body=b"", headers=None):
        self.send_response(code)
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?")[0].rstrip("/") or "/"
        if path in PRIVATE:
            if not user_from(self.headers.get("Cookie")):
                return self._send(302, headers={"Location": "/connexion"})
            body = (ROOT / "pages" / PRIVATE[path]).read_bytes()
            return self._send(200, body, {"Content-Type": "text/html; charset=utf-8"})
        if path in ("/", "/connexion"):
            body = (ROOT / "pages" / "connexion.html").read_bytes()
            return self._send(200, body, {"Content-Type": "text/html; charset=utf-8"})
        return super().do_GET()

    def do_POST(self):
        if self.path != "/connexion":
            return self._send(404)
        n = int(self.headers.get("Content-Length", 0))
        form = parse_qs(self.rfile.read(n).decode())
        email, pw = form.get("email", [""])[0], form.get("mot_de_passe", [""])[0]
        if USERS.get(email) == pw:
            return self._send(303, headers={"Location": "/compte",
                                            "Set-Cookie": f"session={sign(email)}; Path=/; HttpOnly; SameSite=Lax"})
        return self._send(303, headers={"Location": "/connexion?erreur=1"})

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1]) if len(sys.argv) > 1 else 4181), H).serve_forever()
