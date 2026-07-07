# Documents you need (and where each number goes)

Gather these, then either fill `private/input.yaml` yourself or run `/file-itr`
and let the Cursor command read them and fill it for you. Every figure in the
YAML should trace back to one of these.

> **Where to put the files:** drop all of them in **`private/documents/`**. That
> whole folder is git-ignored, so your statements never leave your machine.

| # | Document | Where to get it | Fills these YAML fields |
|---|----------|-----------------|--------------------------|
| 1 | **Form 16** (Part A + B) | Employer / TRACES | `salary.*` (gross 17(1), TDS, employer name + TAN) |
| 2 | **AIS / TIS** (Annual Information Statement) | e-filing portal → Services → AIS | cross-check salary, `other_sources.savings_interest`, `other_sources.dividend`, LTCG |
| 3 | **Broker Tax P&L / capital-gains statement** (Zerodha, Groww, Upstox, Dhan…) | Broker app → *Reports → Tax P&L* for **FY 2025-26** | `fno_business.*` (F&O realised P&L, charges, turnover) and `capital_gains_112A.*` (equity/MF LTCG sale + cost) |
| 4 | **Freelance / professional income** | Your invoices + **bank credits** (Upwork / Fiverr / direct clients) | `profession_44ADA.gross_receipts`, `businesses[]` |
| 5 | **Bank statements — ALL accounts**, full FY + the **31-Mar closing balance** | Net-banking / statement download | `balance_sheet_no_books.cash_and_bank` (sum of closing balances), `banks[]`, and to reconcile receipts/interest |
| 6 | **Depreciation / fixed-asset list** | Your own record of business assets (laptop, phone…) with **opening WDV** | `depreciation.blocks[]` (wdv_open + rate) |
| 7 | **Last year's ITR (AY 2025-26) acknowledgement** | e-filing portal → *View filed returns* | `brought_forward_loss.*` (amount, origin AY, filing date), asset opening WDV |
| 8 | **Bank IFSC codes** | Cheque book / bank site | `banks[].ifsc` |

### Tips per source
- **Broker Tax P&L**: use the **realised** F&O figure (loss = negative `net_pl`);
  put brokerage + STT + exchange + GST + stamp + IPFT into `charges`; use the
  report's **turnover** for the audit test. For LTCG, use grandfathered/actual
  cost as the statement shows.
- **Groww / mutual funds**: the capital-gains statement gives sale value and cost
  for equity/equity-MF → `capital_gains_112A`. LTCG up to ₹1.25 lakh is exempt.
- **Bank closing balance**: `cash_and_bank` **must be > 0** — add up every
  account's balance on 31-Mar (see [ISSUES_AND_FIXES](ISSUES_AND_FIXES.md)).
- **Business codes**: pick the ITR nature-of-business/profession codes that match
  your work (e.g. software/IT professional services). See [FILING_GUIDE](FILING_GUIDE.md#nature-of-business-codes).

---

## Your base draft

The portal auto-fills your **personal info** and your **salary/interest/dividend
from AIS** the moment you start a return. Capture that once as your base:

1. Log in → **e-File → Income Tax Returns → File Income Tax Return**.
2. Choose **AY 2026-27 → ITR-3 → Start**. Let it pre-fill; step through until the
   schedules load (you don't need to fill anything).
3. **F12 → Network**. Trigger a save (or open a schedule) and find a
   `/iec/itrweb/…/save/wzrd` (or `view/wzrd`) request.
4. From its response/request, copy the **`formJSON`** object (the `{"ITR":{"ITR3":…}}`
   part) and save it as `private/base_draft.json`.
   - Easiest: after saving once in the UI, use **`python -m itr_auto.cli --view`**
     with your cookie set — if it returns a draft, copy the `formJSON` into
     `private/base_draft.json`.

You only redo this if your personal details or AIS prefill change. Everything
else you control from `private/input.yaml`.
