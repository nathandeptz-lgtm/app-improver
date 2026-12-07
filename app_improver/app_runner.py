"""Démarre, arrête et reconstruit l'appli cible pour pouvoir la mesurer."""
from __future__ import annotations

import os
import signal
import subprocess
import time
import urllib.request
from pathlib import Path

from .config import AppConfig


def run(cmd: str, cwd: Path, timeout: int = 900) -> tuple[int, str]:
    """Lance une commande shell et renvoie (code, sortie tronquée)."""
    proc = subprocess.run(
        cmd, cwd=cwd, shell=True, capture_output=True, text=True, timeout=timeout
    )
    out = (proc.stdout + "\n" + proc.stderr).strip()
    if len(out) > 6000:
        out = out[:2000] + "\n…[tronqué]…\n" + out[-4000:]
    return proc.returncode, out


class AppRunner:
    def __init__(self, repo: Path, cfg: AppConfig):
        self.repo = repo
        self.cfg = cfg
        self.proc: subprocess.Popen | None = None

    def _wait_ready(self) -> bool:
        deadline = time.time() + self.cfg.ready_timeout_s
        while time.time() < deadline:
            try:
                with urllib.request.urlopen(self.cfg.url, timeout=3) as r:
                    if r.status < 500:
                        return True
            except Exception:
                time.sleep(1)
        return False

    def start(self) -> str:
        """Construit puis démarre l'appli. Renvoie un message d'état."""
        if self.is_up():
            return f"L'appli répond déjà sur {self.cfg.url}."
        if not self.cfg.start_cmd:
            return f"Aucune start_cmd configurée et rien ne répond sur {self.cfg.url}."
        if self.cfg.build_cmd:
            code, out = run(self.cfg.build_cmd, self.repo)
            if code != 0:
                return f"Échec du build (code {code}) :\n{out}"
        self.proc = subprocess.Popen(
            self.cfg.start_cmd, cwd=self.repo, shell=True,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        if self._wait_ready():
            return f"Appli démarrée sur {self.cfg.url}."
        return f"L'appli n'a pas répondu sur {self.cfg.url} en {self.cfg.ready_timeout_s}s."

    def stop(self) -> None:
        if self.proc and self.proc.poll() is None:
            try:
                os.killpg(self.proc.pid, signal.SIGTERM)
                self.proc.wait(timeout=10)
            except Exception:
                os.killpg(self.proc.pid, signal.SIGKILL)
        self.proc = None

    def restart(self) -> str:
        self.stop()
        return self.start()

    def is_up(self) -> bool:
        try:
            with urllib.request.urlopen(self.cfg.url, timeout=2) as r:
                return r.status < 500
        except Exception:
            return False
