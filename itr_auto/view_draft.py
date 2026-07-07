"""Read back the draft the portal ACTUALLY stored (returns/view/wzrd).

Handy to confirm a save stuck, and to check how many schedules are selected.
Two shapes come back:
  * {"formJSON":{...}, "confirmSchJSON":{...}}  -> a DRAFT (schedule list intact)
  * {"ITR":{...}}                               -> a flat VALIDATED snapshot
    (no schedule-selection metadata; the "Select Schedule" page will show 0 —
     re-save the draft to restore it. See docs/ISSUES_AND_FIXES.md.)
"""
from __future__ import annotations

import json
import sys

from . import config
from .save_draft import post


def fetch(confirmed_flag="Y"):
    env = config.load_env()
    body = json.dumps({
        "pan": env["ITR_PAN"], "assessmentyr": env["ITR_AY"],
        "confirmedFlag": confirmed_flag, "loggedInUserId": env["ITR_PAN"],
    }).encode()
    return post(config.VIEW_WZRD_PATH, body)


def main():
    flag = sys.argv[1] if len(sys.argv) > 1 else "Y"
    status, text = fetch(flag)
    print("HTTP", status)
    try:
        d = json.loads(text)
    except json.JSONDecodeError:
        print(text[:1500]); return
    print("top-level keys:", list(d.keys()))
    cs = d.get("confirmSchJSON")
    if isinstance(cs, str):
        cs = json.loads(cs)
    if isinstance(cs, dict):
        sel = sum(1 for c in cs["scheduleSelection"] for ch in c["child"] if ch.get("isSelected"))
        print(f"DRAFT state — {sel} schedules selected")
    elif "ITR" in d:
        print("FLAT validated snapshot — no schedule-selection metadata (0 will show in UI)")


if __name__ == "__main__":
    main()
