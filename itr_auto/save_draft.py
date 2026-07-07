"""POST the built payload to the portal's save/wzrd endpoint (saves your DRAFT).

SAFETY: this acts on your live income-tax account using the session cookie in
private/.env. It only ever saves a *draft* — it never submits or e-verifies.
Defaults to a dry run; pass --send to actually save.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import ssl
import urllib.error
import urllib.request

from . import config

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "out"


def make_ssl_context() -> ssl.SSLContext:
    """Verify TLS properly (we send a live session cookie)."""
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        if os.path.exists("/etc/ssl/cert.pem"):
            return ssl.create_default_context(cafile="/etc/ssl/cert.pem")
        return ssl.create_default_context()


def post(path: str, body_bytes: bytes, timeout: int = 90):
    env = config.load_env()
    config.require_cookie(env)
    url = env["ITR_BASE_URL"] + path
    req = urllib.request.Request(url, data=body_bytes,
                                 headers=config.build_headers(env), method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=make_ssl_context()) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def main() -> None:
    ap = argparse.ArgumentParser(description="Save the ITR draft via the portal API")
    ap.add_argument("--send", action="store_true", help="actually POST (omit for a dry run)")
    ap.add_argument("--payload", default=str(OUT / "payload.json"))
    args = ap.parse_args()

    env = config.load_env()
    config.require_cookie(env)
    body_bytes = pathlib.Path(args.payload).read_bytes()
    print(f"URL     : {env['ITR_BASE_URL'] + config.SAVE_WZRD_PATH}")
    print(f"Payload : {args.payload} ({len(body_bytes):,} bytes)")
    print(f"Cookie  : {env['ITR_COOKIE'][:24]}... ({len(env['ITR_COOKIE'])} chars)")

    if not args.send:
        print("\nDRY RUN — nothing sent. Re-run with --send to save the draft.")
        return

    status, text = post(config.SAVE_WZRD_PATH, body_bytes)
    print(f"\nHTTP {status}")
    try:
        print(json.dumps(json.loads(text), indent=2)[:2000])
    except json.JSONDecodeError:
        print(text[:2000])
    if status in (401, 403, 440):
        print("\nSession expired — capture a fresh cookie into private/.env (see README).")


if __name__ == "__main__":
    main()
