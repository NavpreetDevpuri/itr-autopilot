"""Session + request config.

Loads settings from private/.env (preferred) or ./.env, and builds the exact
HTTP headers the income-tax portal expects. Nothing here is personal — the
actual values come from your git-ignored private/.env.
"""
from __future__ import annotations

import os
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
PRIVATE = ROOT / "private"

# Portal endpoints (same for everyone)
SAVE_WZRD_PATH = "/iec/itrweb/auth/v0.1/returns/save/wzrd"
VALIDATE_WZRD_PATH = "/iec/itrweb/auth/v0.1/returns/validate/wzrd"
VIEW_WZRD_PATH = "/iec/itrweb/auth/v0.1/returns/view/wzrd"

_KNOWN = ("ITR_BASE_URL", "ITR_PAN", "ITR_AY", "ITR_COOKIE",
          "ITR_USER_AGENT", "ITR_INPUT", "ITR_BASE_JSON")


def _read_env_file(path: pathlib.Path, env: dict) -> None:
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        env.setdefault(key.strip(), val.strip())


def load_env() -> dict:
    """Precedence: real environment variables > private/.env > ./.env > defaults."""
    env: dict[str, str] = {}
    for key in _KNOWN:
        if os.environ.get(key):
            env[key] = os.environ[key]
    _read_env_file(PRIVATE / ".env", env)
    _read_env_file(ROOT / ".env", env)
    env.setdefault("ITR_BASE_URL", "https://eportal.incometax.gov.in")
    env.setdefault("ITR_AY", "2026")
    env.setdefault("ITR_INPUT", str(PRIVATE / "input.yaml"))
    env.setdefault("ITR_BASE_JSON", str(PRIVATE / "base_draft.json"))
    return env


def require_cookie(env: dict) -> None:
    cookie = env.get("ITR_COOKIE", "")
    if not cookie or "paste_the_entire" in cookie:
        raise SystemExit(
            "No session cookie set. Copy .env.example to private/.env and paste a "
            "fresh Cookie header (see README > 'Getting your session cookie').")


def build_headers(env: dict) -> dict:
    base = env["ITR_BASE_URL"]
    return {
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-US,en;q=0.9",
        "Content-Type": "application/json",
        "Origin": base,
        "Referer": base + "/iec/foservices/",
        "User-Agent": env.get("ITR_USER_AGENT", ""),
        "sec-ch-ua": '"Chromium";v="148", "Google Chrome";v="148", "Not/A)Brand";v="99"',
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": '"macOS"',
        "Sec-Fetch-Dest": "empty",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Site": "same-origin",
        "sn": "NA",
        "Cookie": env["ITR_COOKIE"],
    }
