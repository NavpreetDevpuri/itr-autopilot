"""Validate the built draft via the portal's returns/validate/wzrd endpoint.

This is the SAME check the site runs on "Proceed to Validate" — it returns the
exact error list you'd see in the UI, so you can fix issues from the terminal
instead of clicking through the portal.

  errCtg "A" = blocking (must fix before you can submit)
  errCtg "B" = advisory (non-blocking; usually safe to proceed)
"""
from __future__ import annotations

import json
import pathlib
import sys

from . import config
from .save_draft import post

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "out"


def build_validate_body(itr_source: str | None = None, raw: bool = False) -> bytes:
    """validate/wzrd wants formData = the complete ITR JSON ({"ITR":{"ITR3":..}}).

    * default: reuse the formJSON we just built (out/payload.json).
    * raw=True + a file path: send that file's EXACT bytes as formData. Use this
      for an UNMODIFIED portal download — its CreationInfo.Digest is intact, so the
      server runs full schema validation instead of a Digest_Invalid wall.
    """
    saved = json.loads((OUT / "payload.json").read_text())
    if itr_source and raw:
        form_data = pathlib.Path(itr_source).read_text()
    elif itr_source:
        itr_json = json.loads(pathlib.Path(itr_source).read_text())
        if "ITR" not in itr_json:
            itr_json = {"ITR": {"ITR3": itr_json}}
        form_data = json.dumps(itr_json, separators=(",", ":"))
    else:
        form_data = json.dumps(json.loads(saved["formData"])["formJSON"], separators=(",", ":"))
    body = {"header": saved["header"], "formData": form_data}
    return json.dumps(body, separators=(",", ":")).encode()


def run(itr_source=None, raw=False):
    status, text = post(config.VALIDATE_WZRD_PATH, build_validate_body(itr_source, raw))
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        print("HTTP", status, text[:1500])
        return status, None
    (OUT / "validation_result.json").write_text(json.dumps(data, indent=2, ensure_ascii=False))
    return status, data


def print_result(status, data):
    print("HTTP", status)
    if not data:
        return
    errs = data.get("errors") or []
    blocking = [e for e in errs if e.get("errCtg") == "A"]
    advisory = [e for e in errs if e.get("errCtg") != "A"]
    print(f"arnNumber   : {data.get('arnNumber')}")
    print(f"errors      : {len(errs)}  (blocking={len(blocking)}, advisory={len(advisory)})")
    for tag, group in (("BLOCKING (must fix)", blocking), ("ADVISORY (usually ok)", advisory)):
        if group:
            print(f"\n== {tag} ==")
            for i, e in enumerate(group, 1):
                print(f"  [{i}] {e.get('errFld')}\n      {e.get('errDesc') or e.get('errCd')}")
    if not blocking:
        print("\nNo blocking errors — the return is ready to submit in the portal.")


def main():
    args = [a for a in sys.argv[1:] if a != "--raw"]
    raw = "--raw" in sys.argv[1:]
    status, data = run(args[0] if args else None, raw=raw)
    print_result(status, data)


if __name__ == "__main__":
    main()
