# Issues we hit & how they're fixed

A field log of every real problem encountered building this, so you understand
why the code does what it does. Error IDs are the portal's; `errCtg "A"` =
blocking, `errCtg "B"` = advisory. Fixes live in `itr_auto/complete.py`,
`build_payload.py`, and `inputs.py`.

## A. Business-rule (blocking, Cat-A) errors

### 1. 44ADA presumptive income "less than 50% of 62(i)"
- **Symptom**: validation blocks with *"If the income is less than 50% of 62(i),
  you are not eligible to avail Section 44ADA."*
- **Cause**: 50% of an **odd** receipts figure ends in `.5` (e.g. ₹40,70,189 →
  ₹20,35,094.5). Declaring the floor (₹20,35,094) is ₹0.50 **below** 50%.
- **Fix**: presumptive income is computed as `ceil(receipts / 2)` in `inputs.py`
  (and a manual `presumptive_income` is rejected if below 50%). Declaring 50%
  **or more** is allowed; the extra rupee has no tax effect.

### 2. "No books of accounts" balance sheet dropped
- **Symptom**: blocking error tied to `DeemedProfitBusUs_Section44AD` / `PARTA_BS`.
- **Cause**: the AY26 return generator **prunes any all-zero user block**. With
  presumptive income present, the no-books block's four amount fields are
  mandatory — so once pruned, the presumptive-income consistency check fails.
- **Fix** (`complete.fix_no_books_bs`): write real closing balances with
  **cash+bank > 0** (from `balance_sheet_no_books.cash_and_bank`), so the block
  survives. Pure disclosure; no effect on taxable income.

### 3. Personal-info blocked by the secondary-address flag
- **Cause**: `PersonalInfo.SecondaryAdd = "N"` means "secondary address is
  *different*", which makes **every** `AlternateAddress` field mandatory.
- **Fix** (`complete.fix_secondary_address`): with a single address the truthful
  answer is `"Y"` (same as primary); drop any stray `AlternateAddress`.

### 4. Missing date of business commencement
- **Fix** (`complete.fix_business_commencement`): set
  `PersonalInfo.DateofBusCommencement` from `taxpayer.business_commencement_date`
  (mandatory once there's business income).

### 5. Dividend total vs quarter-wise mismatch (234C)
- **Fix** (`complete.fix_dividend_quarterly`): split the dividend into the
  quarter-wise `DividendIncUs115BBDA.DateRange`. Small amounts are placed in Q1
  (no tax/interest impact).

### 6. 10(10AA) leave-encashment exemption while employed
- **Cause**: this exemption applies **only on retirement**; claimed while still
  employed, the portal blocks it.
- **Fix** (`complete.fix_leave_encashment_allowance`): zero the exempt-allowance
  breakup, so the exemption is 0 and salary is fully taxed. (`salary.leave_
  encashment_exempt_10_10AA: 0` in the YAML.)

## B. Schema / type errors

### 7. Stock-valuation method as integer
- **Cause**: `MethodOfValClgStk.ValRawMaterial/ValFinishedGoods` are **string
  enums** ("1" = cost or market, whichever is lower), not integers.
- **Fix** (`complete.fix_stock_valuation`): coerce to strings.

### 8. Salary nature-of-employment + empty "NA" rows
- **Fix** (`complete.fix_salary`): set `NatureOfEmployment = "OTH"` (private
  sector) and drop empty perquisite/profit rows whose `NatureDesc` is `"NA"`.

### 9. Audit cash-receipts/payments percentage missing
- **Fix** (`complete.fix_audit_info`): set `AgrOFAllAmtsRcvd` / `AgrOFAllPayMade`
  from `audit.cash_receipts_pct` / `cash_payments_pct` (≤5% supports no audit).

## C. Workflow / portal-state issues

### 10. "Select Schedule" page shows **0 schedules**
- **Symptom**: after resuming (or after "Proceed to Validate"), the Select
  Schedule page shows *"0 schedules are selected"* even though your data is
  intact.
- **Cause**: a saved return has two shapes — a **draft**
  (`{formJSON, confirmSchJSON}`, which carries the schedule-selection list) and a
  **flat validated snapshot** (`{ITR:…}`, which does **not**). A successful
  "Proceed to Validate" collapses the draft into the flat snapshot; going *back*
  to Select Schedule then shows 0. **Your data is not lost.**
- **Fix**: re-save the draft (`--send`), which restores `confirmSchJSON`, then
  Resume. And after validating, go **forward only** (Preview → Submit → e-Verify)
  rather than back to Select Schedule. `--view` tells you which state you're in.

### 11. Data saved but UI shows blank / "00 everywhere"
- **Cause**: a schedule renders its saved values only when its `confirmSchJSON`
  entry has **`isConfirmed = true`** (normally set when you visit + confirm it in
  the wizard). Selecting alone isn't enough.
- **Fix** (`build_payload.build_confirmsch`): mark every schedule the input uses
  as both `isSelected` **and** `isConfirmed`.

### 12. Deselected schedules still appear greyed in the summary
- **Not a bug**: the portal always lists the full schedule catalogue and greys out
  the ones you didn't select. Nothing to fix.

### 20. "Category of Defect A" on the General page — browser cache hides the API-saved draft
- **Symptom**: after `--send`, "Proceed to Validate" shows *"Category of Defect A —
  you will not be allowed to upload"* with several errors on the **Personal
  Information / Part A General** page (residential-status **condition**, A(19)(ai)
  due date, A19(I) Form 10IEA, Portuguese Civil Code 5A, 44AB audit, secondary
  address) — **even though `--view` confirms all those values are in the saved
  draft**, and reloading the same logged-in tab doesn't help.
- **Cause**: the portal's Angular app keeps a **cached copy of the draft in the
  browser**. If you API-save while a stale/blank copy is cached, the form renders
  those fields blank and its front-end validation blocks the upload. It is **not**
  that the API can't set them — the browser simply never reloaded them.
- **Fix — the reliable flow** (this is the important part; it took a 6-error wall to
  0):
  1. In the portal, **log out**.
  2. **Clear the browser cache / site data** for the e-filing site — so it can't
     push a stale UI state back on the way out, and is forced to fetch fresh.
  3. Run **`--send`** to sync the freshly-built draft (needs a valid cookie — grab a
     new one after logging back in if you get HTTP 440).
  4. **Log back in → Resume filing.** The General page now loads the API values.
- **Fallback**: if a field is *still* blank/red, select it by hand and **Confirm**
  the section. Typical answers (resident individual, presumptive professional, **new**
  regime, non-audit): secondary address = **Yes**, due date = **31-Jul-2026**,
  residential condition = **in India ≥ 182 days**, A19(I) = **No**, opt-old-regime =
  **No**, Portuguese 5A = **No**, 44AB = **No**. `complete.fix_filing_status_general`
  already writes these into the draft, so after the clear-cache flow they should load
  pre-selected.

### 21. a2i "range of total sales/turnover/gross receipts" — invalid enum (`UptoOneCr`)
- **Symptom**: General-page error *"a2i. Please select the range of total
  sales/turnover/gross receipts of business — Please Enter Valid input."* (the last
  straggler after the #20 flow clears the rest).
- **Cause**: `PartA_GEN2.AuditInfo.TotalSalesExcOneCr` is a **string enum**. The
  portal's value for "≤ 1 crore" is **`Upto1CR`** (present in *every* portal-generated
  base draft), but the tool used the invalid string **`UptoOneCr`**, and the audit
  overlay wrote that over the portal's correct default → "Please Enter Valid input".
  (Never hit before because the only prior profile used the `Upto10CR` range.)
- **Fix**: `inputs.TURNOVER_RANGES` now uses `Upto1CR` (valid set: `Nil`, `Upto1CR`,
  `Upto10CR`, `Abv10CR`); set `audit.turnover_range: Upto1CR` in the YAML for
  receipts ≤ ₹1 crore.

## D. Session / transport issues

### 13. `[SSL: CERTIFICATE_VERIFY_FAILED]`
- **Fix** (`save_draft.make_ssl_context`): verify TLS via `certifi` (fallback to
  the system CA bundle).

### 14. HTTP 401 / 403 / 440 — session expired
- **Cause**: the portal token expires after minutes of inactivity.
- **Fix**: re-capture the cookie into `private/.env` (README → "Getting your
  session cookie"). The scripts detect these codes and tell you.

### 15. `validate/wzrd` rejects the body / `Digest_Invalid`
- **Cause**: `validate/wzrd` wants the **complete** ITR JSON (`{"ITR":{"ITR3":…}}`),
  not the draft envelope; and an **edited** portal download breaks its
  `CreationInfo.Digest` (an anti-tamper HMAC).
- **Fix** (`validate.py`): by default send just the built `formJSON`; use
  `--raw <file>` to validate an **unmodified** portal download byte-for-byte
  (valid digest → real schema validation, no `Digest_Invalid` wall).

### 17. Capital gains (Schedule 112A) shows 0 — missing per-scrip line items
- **Cause**: the portal computes the 112A gain from the **rows** in
  `Schedule112A.Schedule112ADtls`, not from the summary totals. If that array is
  empty (only `SaleValue112A` / `Balance112A` set), it treats 112A as empty and
  renders the **whole** capital-gains schedule as 0 — the LTCG silently vanishes.
- **Fix** (`build_payload.apply_capital_gains`): always emit at least one detail
  row. Lots bought after 31-Jan-2018 need no grandfathering, so a single
  **consolidated** row (`ISINCode: "INNOTREQUIRD"`, `ShareUnitName: "CONSOLIDATED"`)
  is valid. For FY25-26 every transfer is on/after 23-Jul-2024, so the whole gain
  sits in the **12.5% "AE"** bucket (`Balance112AAE`, `BalanceCGTransferAE`,
  `CurrYrLosses.InLtcg12_5Per`). The quarter-wise `AccruOrRecOfCG` is filled too
  (drives 234C only; nil here).
- **Heads-up — loss interaction (important)**: if you have a current-year
  business/F&O **loss**, Schedule CYLA sets that loss off against this LTCG
  (a business loss *may* be set off against capital gains, s.71). So reporting a
  small LTCG **reduces your carried-forward loss by the LTCG amount**. There is
  **no current-year tax change** (LTCG ≤ ₹1.25L is tax-free regardless), but you
  "spend" that much carry-forward. Still report it — the sale is in your AIS and
  omitting it invites a mismatch notice.

### 18. Schedule 112A CSV upload fails with `common.errors.csv_row_skip`
- **Symptom**: the "Upload CSV" on Schedule 112A silently drops every row and
  toasts `common.errors.csv_row_skip`; nothing populates.
- **Root cause (confirmed from the portal JS, `foreturnsay26`)**: the uploader
  keeps a row **only if** `row.length == expectedFieldCount`; otherwise it emits
  `csv_row_skip` and discards it. It then commits values **positionally**
  (`setJsonDataByKey(field[i], row[i])`) and stores the **raw** cell.
  Two things follow:
  1. **Column count must be exact.** For **AY 2026-27** the ITR-3 Schedule 112A
     grid has **14 columns** and the old **"1b. Share/Unit Transferred
     (Before/on-or-after 23rd July 2024)"** column is **removed** — the entire
     FY 2025-26 is after 23-Jul-2024, so every lot is implicitly "on/after"
     (12.5%). Last year's file had 15 columns **+ a trailing comma** (16 cells)
     → every row skipped. This is the change vs last year's template.
  2. **Column 1a is a code, not the dropdown text.** The cell is stored raw into
     `ShareOnOrBefore`, whose schema values are `"AE"` / `"BE"`
     (After / On-or-Before 31-Jan-2018). Emit the code.
- **Header** must contain the portal's exact field labels (it checks each
  expected label is present); extra columns don't fail the header check but they
  break the row-length test. Note col 14 uses a real minus sign `−` (U+2212).
- **Fix**: `ay_2026_2027/generate_112A_csv.py` now reads the 14 labels straight
  from the portal i18n and emits exactly 14 positional columns (code in 1a, no
  1b, no trailing comma).
- **API note**: the CSV upload and the `save` API write the **same** JSON model
  (`Schedule112A.Schedule112ADtls`). So once a CSV upload populates + saves the
  grid, `--view` returns the portal's exact stored structure, which we can then
  reproduce via the API alone (see #19).

### 19. API-injected 112A renders 0 — we were sending last year's (AY25) schema
- **Symptom**: after `--send`, Schedule CG / 112A shows **0** in the UI and
  preview, even though the save succeeds and `--view` shows the numbers.
- **Root cause (found by diffing `--view` against a CSV-populated draft)**: our
  builder carried **AY 2025-26 fields that AY 2026-27 removed**. When the AY26
  Angular UI loads a draft containing them, the CG/112A binding misfires and
  recomputes 0. The stale fields were:
  - row: `ShareTransferredOnOrBefore` (the old "1b" column)
  - `Schedule112A` summary: `Balance112ABE`, `Balance112AAE`, `TotalBalance112A`
  - `ScheduleCGFor23…SaleOfEquityShareUs112A`: `…TransferBE`, `…TransferAE`,
    `DeductionUs54F`, `DeductionUs54FBE`, `DeductionUs54FAE`
- **Confirmed not the cause**: `confirmSchJSON` flags were already correct
  (`ScheduleCGFor23` and `Schedule112A` both `isSelected=isConfirmed=true`).
- **Fix** (`build_payload.apply_capital_gains`): emit exactly what the portal
  itself stores after a CSV upload — a trimmed **8-field** `Schedule112A`
  summary, a **14-field** detail row (no `ShareTransferredOnOrBefore`), and a
  **2-field** `SaleOfEquityShareUs112A` = `{BalanceCG, CapgainonAssets}`. This
  is the general rule for the API: **mirror the CSV-produced structure, don't
  carry forward removed fields**.

## E. Non-blocking advisories (Category B/D) — safe to proceed

At **upload-level validation** the portal may show *"Category of Defect B/D — You
will be allowed to upload the return"*. These are **advisories, not errors** —
you can click **Proceed To Verification**. The common one for this profile:

### 16. "Dividend in Sch BP vs Sch OS consistency" (dividend advisory)
- **Message**: *"If you are required to prepare/maintain books of account and
  dividend income is reported in Profit & Loss Account, please ensure consistency
  between amount of dividend income reduced in Sch. BP and dividend reported in
  Sch OS. **Please ignore if not applicable.**"*
- **Why it's not applicable here**: under 44ADA + F&O, dividend is **Income from
  Other Sources**, not business income — so it is reported **only in Schedule OS**
  (`DividendGross`) and is **not** in the P&L account (`CreditsToPL.OthIncome.
  Dividends = 0`). There is nothing "reduced" in Sch BP to reconcile, so the
  reminder does not apply.
- **Action**: none. Proceeding is correct. Do **not** artificially add the
  dividend to the P&L just to silence the message — that would be less accurate.
  (The tool already keeps dividend out of the P&L and splits it quarter-wise in
  Sch OS via `complete.fix_dividend_quarterly`.)
