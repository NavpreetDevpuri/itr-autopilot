# itr-autopilot

**Pre-fill your Indian ITR-3 draft from a simple YAML file** — by replaying the
income-tax e-filing portal's own "Save draft" API instead of clicking through
dozens of schedules by hand.

You fill one readable YAML (or let the bundled **Cursor command interview you in
plain English**), run one command, and the tool builds the exact request the
portal's UI sends, validates it against the portal's own validator, and saves it
as a **draft** on your account. Then you just log in → **Resume filing → Preview
→ Submit → e-Verify**.

> This is **your** return, on **your** account, using **your own** login session.
> The tool only ever saves a **draft** — it never submits or e-verifies for you.
> It is a personal convenience tool, not affiliated with the Income Tax Department.
> Always review every figure in the portal before submitting. See [disclaimer](#disclaimer).

Built for the common **salaried + freelancer (44ADA) + F&O trader** case:
presumptive professional income, F&O treated as a non-speculative business
(loss set off + carried forward), depreciation, small LTCG, and multiple banks.

---

## How it works

The portal's "Save" button calls one endpoint:

```
POST https://eportal.incometax.gov.in/iec/itrweb/auth/v0.1/returns/save/wzrd
```

with a JSON body of `{ header, formData:"{formJSON, confirmSchJSON}", loggedInUserId }`,
authenticated by your browser **session cookie**.

Rather than hand-write hundreds of ITR-3 fields, the tool:

```
  private/<profile>/base_draft.json  (portal-prefilled personal info + AIS salary/interest)
  private/<profile>/input.yaml       (computed business / F&O / capital-gains figures)
  itr_auto/data/…catalog             (the standard ITR-3 schedule list)
            │  overlay + schema/business fixes + validate
            ▼
  private/<profile>/out/payload.json  ──▶  save/wzrd  ──▶  draft on your account
```

Everything personal lives in the git-ignored **`private/`** folder. The committed
code contains **no personal data**.

---

## Setup

**1. Install** (Python 3.9+):

```bash
pip install -r requirements.txt
```

**2. Create a profile** — one folder per person (snake_case name). This tool is
multi-user; you can add as many profiles as you like and they never mix.

```bash
name=your_name                                    # e.g. navpreet_singh_devpuri
mkdir -p "private/$name/documents" "private/$name/submissions"
cp .env.example        "private/$name/.env"
cp private/input.example.yaml "private/$name/input.yaml"
```

Edit `private/$name/.env` (PAN, and later the cookie) and fill
`private/$name/input.yaml` with that person's numbers — see **[docs/DOCUMENTS_NEEDED.md](docs/DOCUMENTS_NEEDED.md)**
for exactly which documents each field comes from, and
**[docs/FILING_GUIDE.md](docs/FILING_GUIDE.md)** for what each field means.

**3. Grab the base draft** (once per person): start a fresh ITR-3 on the portal
so it pre-fills personal info + AIS salary/interest, then save that draft as
`private/$name/base_draft.json`. Step-by-step in
[docs/DOCUMENTS_NEEDED.md → "Your base draft"](docs/DOCUMENTS_NEEDED.md#your-base-draft).

**4. Getting your session cookie** (needed for validate / save):

1. Log in to <https://eportal.incometax.gov.in> and open your ITR.
2. **F12 → Network tab**. Click any schedule / hit Save so a request appears.
3. Find a request to a URL containing **`/iec/itrweb/`** → right-click →
   **Copy → Copy as cURL**.
4. From the pasted command, copy the entire string after **`-b '`** (the whole
   cookie header) and paste it as `ITR_COOKIE=` in `private/<profile>/.env`.

> The token expires after a few minutes of inactivity. When you see HTTP
> **401 / 403 / 440**, just re-capture it.

---

## Usage

Easiest — use the **Cursor command** (it asks simple questions, fills the YAML,
and runs the steps for you):

```
/file-itr
```

Or run the CLI directly:

```bash
python -m itr_auto.cli --list-profiles       # list users under private/
python -m itr_auto.cli -p NAME --build        # build payload.json from the YAML (no network)
python -m itr_auto.cli -p NAME --validate     # build + validate against the portal (needs cookie)
python -m itr_auto.cli -p NAME --send         # build + SAVE the draft to that account (needs cookie)
python -m itr_auto.cli -p NAME --view         # read back what the portal currently holds
```

`-p NAME` picks the profile (`private/NAME/`). With a **single** profile it's
auto-selected, so you can drop `-p`. You can also export `ITR_PROFILE=NAME`.

Then finish in the browser: **log in → Resume filing → Preview → Proceed to
Validate → Submit → e-Verify**, moving forward only.

> **Making the General page load (important):** the portal caches the draft in your
> browser, so a fresh `--send` may not show on the **Personal Information / Part A
> General** page until the browser is forced to reload. The reliable flow is:
> **log out → clear the e-filing site's cache/site-data → `--send` → log back in →
> Resume filing.** The General answers then load straight from the API draft (the
> tool fills them via `complete.fix_filing_status_general`). If any field is still
> red, select it and **Confirm** the section. See
> [docs/ISSUES_AND_FIXES.md → #20–21](docs/ISSUES_AND_FIXES.md). Everything else
> (all income schedules + the tax computation) is filled for you.

---

## Troubleshooting

- **HTTP 401 / 403 / 440** — session cookie expired; re-capture it (step 4 above).
- **"Category of Defect A" on the General page** (residential condition, due date,
  Form 10IEA, Portuguese 5A, 44AB, secondary address) — the browser cached a stale
  draft. Fix with the flow: **log out → clear the site's cache → `--send` → log
  back in → Resume filing** (the answers then load). The lone `a2i turnover range`
  straggler was an enum bug (`Upto1CR`, not `UptoOneCr`) — now fixed. See
  [docs/ISSUES_AND_FIXES.md → #20–21](docs/ISSUES_AND_FIXES.md).
- **"Select Schedule" shows 0 schedules** — your return collapsed into the flat
  *validated* snapshot (which has no schedule list). Just `--send` again to
  restore the draft, then Resume. Full explanation in
  [docs/ISSUES_AND_FIXES.md](docs/ISSUES_AND_FIXES.md).
- **"income is less than 50% of 62(i)"** — a 44ADA rule; the tool auto-rounds
  presumptive income *up* to 50%, so this shouldn't happen unless you set a manual
  `presumptive_income` below 50%.
- **"Category of Defect B/D … you will be allowed to upload"** — these are
  **non-blocking advisories**, not errors; you can Proceed To Verification. The
  common dividend Sch-BP/Sch-OS one doesn't apply to this profile — see
  [docs/ISSUES_AND_FIXES.md → section E](docs/ISSUES_AND_FIXES.md).

---

## Project layout

```
itr-autopilot/
├── README.md
├── requirements.txt
├── .env.example                 # copy to private/<profile>/.env
├── docs/
│   ├── DOCUMENTS_NEEDED.md       # which statements/exports each field comes from
│   ├── FILING_GUIDE.md           # how the ITR-3 is filled, schedule by schedule
│   └── ISSUES_AND_FIXES.md       # every gotcha we hit + the fix
├── .cursor/commands/file-itr.md  # the "/file-itr" interview command
├── itr_auto/                     # the code (no personal data)
│   ├── inputs.py  numbers→ figures + local validation
│   ├── build_payload.py  overlay onto base draft
│   ├── complete.py  schema + business-rule fixes
│   ├── validate.py  save_draft.py  view_draft.py  config.py  cli.py
│   └── data/confirmsch_catalog.json   # standard ITR-3 schedule catalog
└── private/                      # YOUR data (git-ignored, except the 2 templates below)
    ├── README.md                 # (committed) what goes in this folder
    ├── input.example.yaml        # (committed) template — copy to <profile>/input.yaml
    └── <profile>/                # one folder per user (snake_case), e.g. navpreet_singh_devpuri
        ├── .env                  # that user's PAN + session cookie
        ├── input.yaml            # that user's real numbers
        ├── base_draft.json       # that user's portal-prefilled base draft
        ├── documents/            # source statements (Form 16, broker, bank…)
        ├── out/                  # generated payloads / API responses
        └── submissions/          # uploaded JSON + ITR-V acknowledgement (ACK*.pdf)
```

---

## Disclaimer

This is an independent, personal-use tool. It is **not** affiliated with,
endorsed by, or connected to the Income Tax Department of India, and it uses an
internal portal endpoint (not the official ERI/API programme). It saves a draft
only; you remain fully responsible for reviewing and filing an accurate return.
Tax rules change every year — verify everything against current law / a
professional. Provided **as-is, without warranty**. See `LICENSE`.
