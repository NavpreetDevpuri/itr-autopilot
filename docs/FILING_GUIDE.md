# ITR-3 filing guide (how the return is built)

This explains what the tool puts where and why, for the **salaried + freelancer
(44ADA) + F&O trader** profile. Numbers below are illustrative (from
`private/input.example.yaml`), not anyone's real data.

## The tax strategy in one paragraph

Freelance/professional receipts are declared under **Section 44ADA** at a
presumptive **50%** (you don't itemise expenses). **F&O** is a *non-speculative
business*, so its realised **loss** + trading charges + **depreciation** are
booked as business expenses; that business loss **sets off** against the 44ADA
profit within the PGBP head, and any remaining loss is **carried forward** (up to
8 years) to offset future business income. Salary and other-sources income stay
as they are. Under the **new regime**, tax often nets to ₹0 with a refund of the
salary TDS, while a large business loss is preserved for the future.

Example flow: 44ADA profit `+20,00,000` − (F&O loss `20,00,000` + charges
`4,00,000` + depreciation `~24,000`) = **net PGBP `≈ −4,49,000`** (a loss),
carried forward; salary and interest taxed under the new-regime slabs.

---

## Schedule by schedule

| Schedule | What it holds | Driven by (YAML) |
|----------|---------------|------------------|
| **Part A – General** | Personal info, filing status, **date of business commencement**, secondary-address flag | `taxpayer.*` |
| **Part A – Gen 2 (Audit)** | 44AA/44AB/92E flags, turnover range, cash receipt/payment % | `audit.*` |
| **Part A – P&L** (`PARTA_PL`) | 44ADA gross receipts + presumptive income; F&O loss & charges & depreciation as **debits**; commodity net as credit | `profession_44ADA.*`, `fno_business.*`, `depreciation.*` |
| **Part A – Balance Sheet** (`PARTA_BS`) | "No books of accounts" closing balances (cash+bank, debtors, creditors, stock) | `balance_sheet_no_books.*` |
| **Part A – OI** | Method of accounting (mercantile), stock-valuation method | fixed |
| **Schedule S** | Salary breakup, employer, standard deduction | `salary.*` (usually from AIS base) |
| **Schedule OS** | Interest + dividend; dividend split quarter-wise (for 234C) | `other_sources.*` |
| **Schedule BP** | Net PGBP = 44ADA presumptive **+** regular P&L result (loss), with depreciation add-back handling | computed |
| **Schedule DPM / DEP** | Depreciation on plant & machinery by block rate; summary | `depreciation.blocks[]` |
| **Schedule CG / 112A** | LTCG on listed equity/MF (u/s 112A) | `capital_gains_112A.*` |
| **Schedule CYLA / BFLA** | Current-year & brought-forward loss adjustment (portal recomputes) | derived |
| **Schedule CFL** | Loss carried forward, incl. brought-forward business loss | `brought_forward_loss.*` |
| **Schedule VI-A** | Chapter VI-A deductions (nil under the new regime) | nil |
| **Schedule AMT / AMTC** | Alternate Minimum Tax + credit | nil |
| **Part B – TI / TTI** | Total income + tax computation (portal recomputes) | derived |
| **Bank details** (in Part B-TTI) | All accounts; one nominated for refund | `banks[]` |

The **derived** schedules (CYLA/BFLA/Part B-TI/TTI) are recomputed by the portal
from your inputs when the return is generated — the tool marks them selected so
they render, but never fights the portal's math.

---

## Key rules the tool bakes in

- **44ADA presumptive ≥ 50%**: presumptive income is `ceil(50% of receipts)`.
  If receipts are odd, 50% ends in `.5` and **must round up** (₹…094.5 → ₹…095),
  else the portal blocks with *"income is less than 50% of 62(i)"*.
- **No-books balance sheet cash > 0**: the AY26 generator drops an all-zero
  no-books block, which then fails the presumptive-income check — so
  `cash_and_bank` must be your real (positive) closing balance.
- **Secondary address = "Y"** when you have a single address (means "same as
  primary"); "N" would demand a full alternate address.
- **10(10AA) leave encashment** is taxable while still employed → not claimed.
- **Date of business commencement** is mandatory once there's business income.
- **Dividend** needs a quarter-wise split for interest u/s 234C.

Full backstory for each in [ISSUES_AND_FIXES.md](ISSUES_AND_FIXES.md).

---

## Nature-of-business codes

Pick codes matching your work; put them in `profession_44ADA.businesses[].code`
(profession) and `fno_business.nature.code`. Common ones:

| Code | Description |
|------|-------------|
| `16019` | Other professional services (IT / software freelancing) |
| `14001` | Software development |
| `16005` | Other IT-enabled / consultancy services |
| `13018` | Financial intermediation / trading (used for F&O) |

The exact list is in the portal's dropdowns; these are the codes this profile
uses. Choose what truthfully describes your work.

---

## After the tool runs

`--send` saves a **draft**. Finish in the portal, forward only:

**Log in → Resume filing → (Select Schedule → Continue) → Preview → Proceed to
Validate → Submit → e-Verify.**

Don't go *back* to "Select Schedule" after validating (see the "0 schedules"
note in [ISSUES_AND_FIXES.md](ISSUES_AND_FIXES.md)).
