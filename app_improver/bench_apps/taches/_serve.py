"""Outil commun aux vérifications : sert une copie du site sur un port libre (protégé, ne pas modifier)."""
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def serve(src: Path):
    tmp = Path(tempfile.mkdtemp()) / "site"
    shutil.copytree(src, tmp, ignore=shutil.ignore_patterns("node_modules", ".git", "*.py", "*.toml", ".app-improver"))
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "-d", str(tmp), "-b", "127.0.0.1"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1)
    return tmp, f"http://127.0.0.1:{port}", srv


def browser(pw):
    try:
        return pw.chromium.launch()
    except Exception:
        import os
        if os.path.exists("/opt/pw-browsers/chromium"):
            return pw.chromium.launch(executable_path="/opt/pw-browsers/chromium")
        return pw.chromium.launch(channel="chrome")
