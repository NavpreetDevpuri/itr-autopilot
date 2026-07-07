"""One command to go from YAML -> validated draft on the portal.

    python -m itr_auto.cli                       # build + validate (no writes)
    python -m itr_auto.cli --input private/x.yaml # use a specific input file
    python -m itr_auto.cli --send                # build + SAVE the draft (writes!)
    python -m itr_auto.cli --view                # read back the current server draft

Typical flow:
    1) fill private/input.yaml   2) --validate until 0 blocking errors
    3) --send   4) log in to the portal -> Resume filing -> Preview -> Submit -> e-Verify
"""
from __future__ import annotations

import argparse
import json
import pathlib

from . import build_payload, config, inputs, save_draft, validate, view_draft

OUT = pathlib.Path(__file__).resolve().parent.parent / "out"


def _build(args):
    env = config.load_env()
    F = inputs.load_figures(args.input or env["ITR_INPUT"])
    body = build_payload.build(F, args.base or env["ITR_BASE_JSON"])
    OUT.mkdir(exist_ok=True)
    (OUT / "payload.json").write_text(json.dumps(body, separators=(",", ":")))
    (OUT / "payload_pretty.json").write_text(
        json.dumps({**body, "formData": json.loads(body["formData"])}, indent=2, ensure_ascii=False))
    fd = json.loads(body["formData"])
    n_sel = sum(1 for c in fd["confirmSchJSON"]["scheduleSelection"]
                for ch in c["child"] if ch.get("isSelected"))
    print(f"[build] out/payload.json ({len(body['formData']):,} bytes) — {n_sel} schedules · "
          f"PAN {F.PAN} · AY {F.AY} · net PGBP {F.PGBP_NET:,}")
    return F


def main():
    ap = argparse.ArgumentParser(description="itr-autopilot: YAML -> ITR-3 draft")
    ap.add_argument("--input", help="path to input YAML (default: $ITR_INPUT or private/input.yaml)")
    ap.add_argument("--base", help="path to captured base draft (default: $ITR_BASE_JSON)")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--build", action="store_true", help="build the payload only (no network)")
    g.add_argument("--validate", action="store_true", help="build + validate via the portal")
    g.add_argument("--send", action="store_true", help="build + SAVE the draft to your account")
    g.add_argument("--view", action="store_true", help="read back the current server draft")
    args = ap.parse_args()

    if args.view:
        status, text = view_draft.fetch()
        print("HTTP", status)
        try:
            d = json.loads(text)
        except json.JSONDecodeError:
            print(text[:800]); return
        cs = d.get("confirmSchJSON")
        if isinstance(cs, str):
            cs = json.loads(cs)
        if isinstance(cs, dict):
            sel = sum(1 for c in cs["scheduleSelection"] for ch in c["child"] if ch.get("isSelected"))
            print(f"DRAFT state — {sel} schedules selected")
        elif "ITR" in d:
            print("FLAT validated snapshot (0 schedules will show; re-save to restore).")
        return

    _build(args)          # always build first
    if args.build:
        print("Next:  python -m itr_auto.cli --validate")
        return
    if args.send:
        status, text = save_draft.post(config.SAVE_WZRD_PATH, (OUT / "payload.json").read_bytes())
        print(f"[send] HTTP {status}: {text[:200]}")
        if status in (401, 403, 440):
            print("Session expired — refresh the cookie in private/.env.")
        else:
            print("Draft saved. Log in -> Resume filing -> Preview -> Submit -> e-Verify.")
        return
    # default (or --validate): validate
    status, data = validate.run()
    validate.print_result(status, data)
    if status in (401, 403, 440):
        print("\n(Set a fresh cookie in private/.env to validate against the portal.)")


if __name__ == "__main__":
    main()
