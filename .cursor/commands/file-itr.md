# /file-itr — interview me and fill my ITR-3

You are helping a non-expert prepare an **Indian ITR-3 draft** with this repo
(`itr-autopilot`). Guide them in **simple, friendly language** — assume they know
their money but not tax jargon. Never expose or commit personal data (it all
lives in the git-ignored `private/` folder).

## Before you start
1. Read `docs/DOCUMENTS_NEEDED.md`, `docs/FILING_GUIDE.md`, and `private/input.example.yaml`
   so you know every field and where its number comes from.
2. **Pick the profile** (one folder per person). Ask whose return this is and use a
   snake_case name (e.g. `navpreet_singh_devpuri`); `python -m itr_auto.cli --list-profiles`
   shows existing ones. Create it if missing:
   `name=<snake_name>; mkdir -p "private/$name/documents" "private/$name/submissions"; cp private/input.example.yaml "private/$name/input.yaml"; cp .env.example "private/$name/.env"`
3. Tell the user, in one short paragraph, what you'll do: ask a few questions,
   fill `private/<profile>/input.yaml`, validate it against the portal, and save a
   **draft** they'll review and submit themselves.

## How to interview
Ask **one topic at a time**, in plain English, using multiple-choice where it
helps. For each topic, say which document to look at. Skip topics that don't
apply. Suggested order and phrasing:

1. **Who are you filing for** — PAN, and confirm the year is FY 2025-26 / AY 2026-27.
2. **Job salary** — "From your Form 16, what's your gross salary and the tax (TDS)
   deducted? Employer name + TAN?" (Note: standard deduction ₹75,000 is automatic;
   don't claim leave-encashment exemption unless they actually retired.)
3. **Freelance / consulting income** — "Total money you received from clients
   (Upwork / Fiverr / direct clients) this year? List each client." Explain 44ADA in one line:
   "You'll declare 50% of this as profit and pay no tax on the rest — no expense
   receipts needed." (The tool rounds 50% up automatically.)
4. **F&O / trading** — "Open your broker's *Tax P&L* report for FY 2025-26. What's
   the realised F&O profit or loss, total charges, and turnover?" Explain: "A
   trading loss is good here — it cancels other business profit and the rest is
   saved for future years."
5. **Shares / mutual funds sold** — "Any long-term equity/MF sales? Give sale value
   and cost (from broker/Groww statement)." (Under ₹1.25L gain is tax-free.)
6. **Interest & dividend** — savings-bank interest and dividend (cross-check AIS).
7. **Business assets (depreciation)** — "Any laptop/phone used for work? Give this
   year's opening value; I'll apply the standard rate (40% computers, 15% phones)."
8. **Old losses** — "Did last year's return carry forward a business loss? Amount,
   which year, and the filing date (from that acknowledgement)."
9. **Bank closing balances** — "Total balance across all your accounts on
   31-March-2026?" (Must be > 0.) Then each account: number, IFSC, bank name, and
   which one should receive any refund.
10. **Audit answers** — usually: 44AA yes, 44AB no, only-presumptive no, turnover
    range, cash ≤5%. Confirm rather than over-explain.

Write answers into `private/<profile>/input.yaml` as you go (edit the file, keep
the comments). Don't invent numbers — if unsure, ask again or leave a clear `TODO`.

## Then run it
1. Build + validate locally and against the portal:
   `python -m itr_auto.cli -p <profile> --validate`
   - If it needs a cookie, walk them through **README → "Getting your session
     cookie"** (F12 → Network → copy the `/iec/itrweb/` request's cookie into
     `private/<profile>/.env`).
   - Fix any **blocking (Cat-A)** errors it reports (consult
     `docs/ISSUES_AND_FIXES.md`); advisory (Cat-B) ones are usually fine.
2. When there are **0 blocking errors**, confirm with the user, then save the
   draft: `python -m itr_auto.cli -p <profile> --send`. After they submit + e-Verify
   in the browser, save the downloaded ITR-V acknowledgement (ACK*.pdf) into
   `private/<profile>/submissions/`.
3. **The General-page flow (so the Personal Information answers actually show up)**:
   the portal caches the draft in the browser, so after `--send` the **Personal
   Information / Part A General** page may throw *"Category of Defect A"* with fields
   blank (residential-status condition, A(19)(ai) due date, A19(I) Form 10IEA,
   Portuguese 5A, 44AB audit, secondary address) even though they're in the saved
   draft. The reliable fix is a forced clean reload: **log out → clear the e-filing
   site's cache/site-data → `--send` (re-capture the cookie if 440) → log back in →
   Resume filing.** The answers then load from the API draft (the tool sets them via
   `complete.fix_filing_status_general`). If a field is still red, select it and
   **Confirm** the section. Typical answers (resident individual, presumptive
   professional, new regime, non-audit): secondary address = **Yes**; due date =
   **31-Jul-2026**; residential condition = **in India ≥ 182 days**; A19(I) = **No**;
   opt old regime = **No**; Portuguese 5A = **No**; 44AB = **No**. Ensure
   `audit.turnover_range` is a valid enum (**`Upto1CR`** / `Upto10CR` / `Abv10CR` /
   `Nil`) — an "a2i range of turnover — Please Enter Valid input" error means a bad
   value. See `docs/ISSUES_AND_FIXES.md → #20–21`.
4. Tell them the finishing steps in the browser (forward only): **log in →
   Resume filing → [Confirm Personal Information] → Preview → Proceed to Validate →
   Submit → e-Verify** — and that they must **review every figure themselves**
   before submitting.

## Guardrails
- Only ever save a **draft**; never claim to submit or e-verify for them.
- Keep all personal values in `private/` — never print secrets (cookie) or write
  real data into committed files.
- Be encouraging and concise. Show the computed summary (`--build` output) so they
  can sanity-check totals before saving.
