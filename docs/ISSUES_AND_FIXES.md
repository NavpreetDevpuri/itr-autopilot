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
