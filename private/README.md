# private/ — your data only (git-ignored)

Everything in this folder is **ignored by git** (except this README). Nothing
here is ever committed or pushed. This is where all your real, sensitive data
lives.

## What to put here

```
private/
├── .env               # copy of .env.example with your PAN + session cookie
├── input.example.yaml # committed template (fake numbers) — copy it to input.yaml
├── input.yaml         # your real numbers (git-ignored)
├── base_draft.json    # your portal-prefilled base draft (see docs/DOCUMENTS_NEEDED.md)
├── documents/         # drop your source statements here (also ignored)
│   ├── Form16.pdf
│   ├── broker_tax_pnl_FY2025-26.xlsx     # Zerodha / Groww / Upstox …
│   ├── bank_statement_*.pdf / .xlsx
│   └── AIS.pdf
└── out/               # generated payloads / validation results
```

## Setup

```bash
cp ../.env.example .env
cp input.example.yaml input.yaml
mkdir -p documents
```

Then put your statements in `documents/` and run `/file-itr` (the Cursor command
will read them and fill `input.yaml`), or edit `input.yaml` by hand.

> Tip: keep last year's ITR acknowledgement here too — it has your brought-forward
> loss and asset opening values.
