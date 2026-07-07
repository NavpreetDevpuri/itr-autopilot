"""One command to go from YAML -> validated draft on the portal.

    python -m itr_auto.cli --list-profiles          # show users under private/
    python -m itr_auto.cli -p alice --validate       # build + validate for 'alice'
    python -m itr_auto.cli -p alice --send            # build + SAVE the draft (writes!)
    python -m itr_auto.cli -p alice --view            # read back the server draft

If there is exactly one profile it is used automatically (so a single user can
skip -p). Each profile is a folder private/<profile>/ with its own .env,
input.yaml, base_draft.json, documents/, out/ and submissions/.

Typical flow:
    1) fill private/<profile>/input.yaml   2) --validate until 0 blocking errors
    3) --send   4) log in to the portal -> Resume filing -> Preview -> Submit -> e-Verify
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib

from . import build_payload, config, inputs, save_draft, validate, view_draft


def _build(args, out: pathlib.Path):
    env = config.load_env()
    F = inputs.load_figures(args.input or env["ITR_INPUT"])
    body = build_payload.build(F, args.base or env["ITR_BASE_JSON"])
    (out / "payload.json").write_text(json.dumps(body, separators=(",", ":")))
    (out / "payload_pretty.json").write_text(
        json.dumps({**body, "formData": json.loads(body["formData"])}, indent=2, ensure_ascii=False))
    fd = json.loads(body["formData"])
    n_sel = sum(1 for c in fd["confirmSchJSON"]["scheduleSelection"]
                for ch in c["child"] if ch.get("isSelected"))
    print(f"[build] {out}/payload.json ({len(body['formData']):,} bytes) — {n_sel} schedules · "
          f"PAN {F.PAN} · AY {F.AY} · net PGBP {F.PGBP_NET:,}")
    return F


def _select_profile(explicit):
    """Resolve which profile to use; error clearly when it's ambiguous."""
    profs = config.list_profiles()
    profile = explicit or os.environ.get("ITR_PROFILE")
    if not profile:
        if len(profs) == 1:
            profile = profs[0]
        elif len(profs) > 1:
            raise SystemExit(
                "Several profiles exist — choose one with  --profile <name>\n"
                f"  available: {', '.join(profs)}")
    if profile:
        pdir = config.profile_dir(profile)
        if not pdir.exists():
            raise SystemExit(
                f"Profile '{profile}' not found at {pdir}.\n"
                f"  available: {', '.join(profs) if profs else '(none)'}\n"
                f"  create it: mkdir -p private/{profile}/documents private/{profile}/submissions && "
                f"cp .env.example private/{profile}/.env && "
                f"cp private/input.example.yaml private/{profile}/input.yaml")
        os.environ["ITR_PROFILE"] = profile   # so every module resolves the same user
        print(f"[profile] {profile}")
    return profile


def main():
    ap = argparse.ArgumentParser(description="itr-autopilot: YAML -> ITR-3 draft")
    ap.add_argument("--profile", "-p", help="which private/<profile> to use "
                    "(default: the only one, or $ITR_PROFILE)")
    ap.add_argument("--list-profiles", action="store_true", help="list profiles and exit")
    ap.add_argument("--input", help="override the input YAML path")
    ap.add_argument("--base", help="override the captured base-draft path")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--build", action="store_true", help="build the payload only (no network)")
    g.add_argument("--validate", action="store_true", help="build + validate via the portal")
    g.add_argument("--send", action="store_true", help="build + SAVE the draft to your account")
    g.add_argument("--view", action="store_true", help="read back the current server draft")
    g.add_argument("--capture-base", action="store_true",
                   help="fetch the portal's prefilled draft and save it as this "
                        "profile's base_draft.json (do this once per new profile)")
    args = ap.parse_args()

    if args.list_profiles:
        profs = config.list_profiles()
        print("Profiles in private/:", ", ".join(profs) if profs else "(none)")
        return

    _select_profile(args.profile)
    out = config.out_dir()

    if args.capture_base:
        env = config.load_env()
        base_path = pathlib.Path(env["ITR_BASE_JSON"])
        status, text = view_draft.fetch()
        print("HTTP", status)
        try:
            d = json.loads(text)
        except json.JSONDecodeError:
            print(text[:400])
            print("\nNo draft to capture yet. On the portal: e-File -> Income Tax "
                  "Returns -> File ITR -> AY 2026-27 -> ITR-3 -> Start, step through "
                  "until the schedules load, Save once, then re-run --capture-base.")
            return
        base = d.get("formJSON", d if "ITR" in d else None)
        if isinstance(base, str):
            base = json.loads(base)
        if not (isinstance(base, dict) and "ITR" in base):
            print("Unexpected response shape; keys:", list(d.keys()))
            (out / "server_draft.json").write_text(text)
            print(f"Saved raw response to {out}/server_draft.json for inspection.")
            return
        base_path.write_text(json.dumps(base, ensure_ascii=False, indent=2))
        forms = list(base["ITR"].keys())
        print(f"[capture-base] wrote {base_path}  (ITR form: {', '.join(forms)})")
        print("Next:  python -m itr_auto.cli -p", env.get("ITR_PROFILE", ""), "--validate")
        return

    if args.view:
        status, text = view_draft.fetch()
        print("HTTP", status)
        try:
            d = json.loads(text)
        except json.JSONDecodeError:
            print(text[:800]); return
        (out / "server_draft.json").write_text(text)
        cs = d.get("confirmSchJSON")
        if isinstance(cs, str):
            cs = json.loads(cs)
        if isinstance(cs, dict):
            sel = sum(1 for c in cs["scheduleSelection"] for ch in c["child"] if ch.get("isSelected"))
            print(f"DRAFT state — {sel} schedules selected  ({out}/server_draft.json)")
        elif "ITR" in d:
            print("FLAT validated snapshot (0 schedules will show; re-save to restore).")
        return

    _build(args, out)          # always build first
    if args.build:
        print("Next:  python -m itr_auto.cli --validate")
        return
    if args.send:
        status, text = save_draft.post(config.SAVE_WZRD_PATH, (out / "payload.json").read_bytes())
        print(f"[send] HTTP {status}: {text[:200]}")
        if status in (401, 403, 440):
            print("Session expired — refresh the cookie in private/<profile>/.env.")
        else:
            print("Draft saved. Log in -> Resume filing -> Preview -> Submit -> e-Verify.")
        return
    # default (or --validate): validate
    status, data = validate.run()
    validate.print_result(status, data)
    if status in (401, 403, 440):
        print("\n(Set a fresh cookie in private/<profile>/.env to validate against the portal.)")


if __name__ == "__main__":
    main()
