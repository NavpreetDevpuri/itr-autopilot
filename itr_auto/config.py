"""Session + request config, with multi-user profiles.

Each user is a folder under ``private/<profile>/`` holding their OWN data:

    private/
    ├── README.md                 (committed)
    ├── input.example.yaml        (committed template)
    └── navpreet_singh_devpuri/   ← a profile (git-ignored)
        ├── .env                  (that user's PAN + session cookie)
        ├── input.yaml            (that user's figures)
        ├── base_draft.json       (that user's portal-prefilled base)
        ├── documents/            (that user's source statements)
        ├── out/                  (that user's generated payloads/responses)
        └── submissions/          (final uploaded JSON + ITR-V acknowledgement)

Pick a profile with the CLI ``--profile`` flag or the ``ITR_PROFILE`` env var.
If exactly one profile exists it is used automatically. A legacy flat
``private/.env`` (no profile folder) still works.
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
          "ITR_USER_AGENT", "ITR_INPUT", "ITR_BASE_JSON", "ITR_PROFILE")


# --------------------------------------------------------------------------- #
#  Profiles                                                                    #
# --------------------------------------------------------------------------- #
def list_profiles() -> list[str]:
    """Profile folders under private/ (those that hold a .env or input.yaml)."""
    if not PRIVATE.exists():
        return []
    return sorted(
        p.name for p in PRIVATE.iterdir()
        if p.is_dir() and ((p / ".env").exists() or (p / "input.yaml").exists()))


def resolve_profile(explicit: str | None = None) -> str | None:
    """explicit arg > $ITR_PROFILE > the only profile (if exactly one) > None."""
    prof = explicit or os.environ.get("ITR_PROFILE")
    if prof:
        return prof
    profs = list_profiles()
    return profs[0] if len(profs) == 1 else None


def profile_dir(profile: str | None) -> pathlib.Path:
    """Folder holding a profile's data (falls back to flat private/ if None)."""
    return (PRIVATE / profile) if profile else PRIVATE


def out_dir(profile: str | None = None) -> pathlib.Path:
    """Per-profile scratch dir for generated payloads / API responses."""
    d = profile_dir(resolve_profile(profile)) / "out"
    d.mkdir(parents=True, exist_ok=True)
    return d


# --------------------------------------------------------------------------- #
#  Environment                                                                 #
# --------------------------------------------------------------------------- #
def _read_env_file(path: pathlib.Path, env: dict) -> None:
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        env.setdefault(key.strip(), val.strip())


def load_env(profile: str | None = None) -> dict:
    """Precedence: real env vars > private/<profile>/.env > private/.env > ./.env."""
    env: dict[str, str] = {}
    for key in _KNOWN:
        if os.environ.get(key):
            env[key] = os.environ[key]
    profile = resolve_profile(profile)
    pdir = profile_dir(profile)
    _read_env_file(pdir / ".env", env)        # per-profile (preferred)
    _read_env_file(PRIVATE / ".env", env)     # legacy flat layout
    _read_env_file(ROOT / ".env", env)
    env.setdefault("ITR_BASE_URL", "https://eportal.incometax.gov.in")
    env.setdefault("ITR_AY", "2026")
    env["ITR_PROFILE"] = profile or ""
    env.setdefault("ITR_INPUT", str(pdir / "input.yaml"))
    env.setdefault("ITR_BASE_JSON", str(pdir / "base_draft.json"))
    return env


def require_cookie(env: dict) -> None:
    cookie = env.get("ITR_COOKIE", "")
    if not cookie or "paste_the_entire" in cookie:
        prof = env.get("ITR_PROFILE") or "<profile>"
        raise SystemExit(
            f"No session cookie set for profile '{prof}'. Copy .env.example to "
            f"private/{prof}/.env and paste a fresh Cookie header "
            "(see README > 'Getting your session cookie').")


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
