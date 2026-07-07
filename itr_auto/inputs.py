"""Load + validate the input YAML and resolve it into ready-to-use figures.

This is where you turn a human-friendly YAML into the exact numbers the ITR
needs. It also runs the *same business rules the portal enforces* (the ones we
learned the hard way — e.g. 44ADA presumptive income must be >= 50% of gross
receipts, no-books cash+bank must be > 0, IFSC must be well-formed), so you
catch problems locally before ever hitting the API.

Nothing personal lives here — the values come from your git-ignored YAML
(default: private/input.yaml, or $ITR_INPUT, or the --input CLI flag).
"""
from __future__ import annotations

import math
import os
import pathlib
import re
from types import SimpleNamespace

try:
    import yaml
except ImportError:  # pragma: no cover
    raise SystemExit("PyYAML is required.  pip install -r requirements.txt")

ROOT = pathlib.Path(__file__).resolve().parent.parent

PAN_RE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
IFSC_RE = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TURNOVER_RANGES = {"Nil", "UptoOneCr", "Upto10CR", "Abv10CR"}
CASH_PCT = {"Upto5Per", "Abv5Per"}

# Quarter of accrual for the CG "accrual/receipt" table (used only for 234C).
# Maps a friendly q1..q5 to the portal's DateRange keys.
QUARTER_KEYS = {
    "q1": "Upto15Of6",          # up to 15 Jun
    "q2": "Upto15Of9",          # 16 Jun - 15 Sep
    "q3": "Up16Of9To15Of12",    # 16 Sep - 15 Dec
    "q4": "Up16Of12To15Of3",    # 16 Dec - 15 Mar
    "q5": "Up16Of3To31Of3",     # 16 Mar - 31 Mar
}


class InputError(SystemExit):
    """Raised (as a clean exit) when the YAML fails validation."""


def _resolve_path(path=None) -> pathlib.Path:
    if path:
        return pathlib.Path(path)
    if os.environ.get("ITR_INPUT"):
        return pathlib.Path(os.environ["ITR_INPUT"])
    from . import config   # local import avoids any import-order surprises
    return config.profile_dir(config.resolve_profile()) / "input.yaml"


def load(path=None) -> dict:
    p = _resolve_path(path)
    if not p.exists():
        raise InputError(
            f"Input file not found: {p}\n"
            f"Create it, e.g.:  cp private/input.example.yaml {p}")
    data = yaml.safe_load(p.read_text()) or {}
    validate(data)
    return data


# --------------------------------------------------------------------------- #
#  Validation — mirrors the portal's own blocking rules                        #
# --------------------------------------------------------------------------- #
def validate(d: dict) -> None:
    errs: list[str] = []

    def need(cond, msg):
        if not cond:
            errs.append(msg)

    tp = d.get("taxpayer", {})
    need(isinstance(tp, dict) and PAN_RE.match(str(tp.get("pan", ""))),
         "taxpayer.pan must look like ABCDE1234F (5 letters, 4 digits, 1 letter).")
    need(str(tp.get("assessment_year", "")).isdigit(),
         "taxpayer.assessment_year must be the AY start year, e.g. 2026 for AY 2026-27.")
    for k in ("business_commencement_date",):
        v = tp.get(k)
        if v is not None:
            need(DATE_RE.match(str(v)), f"taxpayer.{k} must be YYYY-MM-DD.")

    prof = d.get("profession_44ADA")
    if prof:
        receipts = prof.get("gross_receipts", 0) or 0
        need(receipts > 0, "profession_44ADA.gross_receipts must be > 0 if the section is present.")
        override = prof.get("presumptive_income")
        if override is not None:
            need(override >= math.ceil(receipts / 2),
                 f"profession_44ADA.presumptive_income ({override}) is below 50% of receipts "
                 f"({math.ceil(receipts/2)}). Under 44ADA it must be at least 50%.")
        for b in prof.get("businesses", []) or []:
            need(b.get("name") and b.get("code"),
                 "each profession_44ADA.businesses entry needs a non-empty name and code.")

    fno = d.get("fno_business")
    if fno:
        need((fno.get("charges", 0) or 0) >= 0, "fno_business.charges cannot be negative.")
        nat = fno.get("nature", {})
        need(nat.get("code") and nat.get("desc"),
             "fno_business.nature needs a code and desc (e.g. 13018 / 'F&O trading').")

    for blk in (d.get("depreciation", {}) or {}).get("blocks", []) or []:
        rate = blk.get("rate")
        need(isinstance(rate, (int, float)) and 0 < rate <= 100,
             f"depreciation block {blk.get('name')!r}: rate must be a percent in (0,100].")
        need((blk.get("wdv_open", 0) or 0) >= 0,
             f"depreciation block {blk.get('name')!r}: wdv_open cannot be negative.")

    cg = d.get("capital_gains_112A")
    if cg:
        sale = cg.get("sale_value", 0) or 0
        cost = cg.get("cost", 0) or 0
        need(sale > 0, "capital_gains_112A.sale_value must be > 0 if the section is present.")
        need(cost >= 0, "capital_gains_112A.cost cannot be negative.")
        q = cg.get("gain_quarter")
        need(q is None or str(q).lower() in QUARTER_KEYS,
             "capital_gains_112A.gain_quarter must be one of q1..q5 (quarter the net LTCG accrued).")

    bs = d.get("balance_sheet_no_books")
    if prof or fno:
        need(isinstance(bs, dict), "balance_sheet_no_books is required when you have business/profession income.")
        if isinstance(bs, dict):
            need((bs.get("cash_and_bank", 0) or 0) > 0,
                 "balance_sheet_no_books.cash_and_bank MUST be > 0 — the portal drops an all-zero "
                 "no-books block, which then fails the presumptive-income check. Put your real "
                 "closing cash+bank balance (from your bank statements).")

    banks = d.get("banks", []) or []
    need(len(banks) >= 1, "at least one bank account is required (for any refund).")
    refund_flags = [b for b in banks if b.get("refund")]
    need(len(refund_flags) >= 1, "mark exactly one bank with refund: true (where a refund should be credited).")
    for b in banks:
        need(IFSC_RE.match(str(b.get("ifsc", ""))),
             f"bank {b.get('account_no')}: ifsc '{b.get('ifsc')}' is not a valid IFSC "
             "(format: 4 letters + '0' + 6 chars, e.g. ABCD0123456).")
        need(str(b.get("account_no", "")).isdigit(),
             f"bank {b.get('account_no')}: account_no must be digits only.")

    audit = d.get("audit", {})
    need(str(audit.get("turnover_range", "Upto10CR")) in TURNOVER_RANGES,
         f"audit.turnover_range must be one of {sorted(TURNOVER_RANGES)}.")
    for k in ("cash_receipts_pct", "cash_payments_pct"):
        v = audit.get(k, "Upto5Per")
        need(str(v) in CASH_PCT, f"audit.{k} must be one of {sorted(CASH_PCT)}.")

    if errs:
        raise InputError("Input validation failed:\n  - " + "\n  - ".join(errs))


# --------------------------------------------------------------------------- #
#  Resolve — compute every derived figure (this is where 44ADA rounds up)      #
# --------------------------------------------------------------------------- #
def _yn(v) -> str:
    return "Y" if v else "N"


def resolve(d: dict) -> SimpleNamespace:
    tp = d["taxpayer"]
    sal = d.get("salary", {}) or {}
    prof = d.get("profession_44ADA", {}) or {}
    fno = d.get("fno_business", {}) or {}
    dep = d.get("depreciation", {}) or {}
    cg = d.get("capital_gains_112A", {}) or {}
    os_ = d.get("other_sources", {}) or {}
    bf = d.get("brought_forward_loss", {}) or {}
    bs = d.get("balance_sheet_no_books", {}) or {}
    audit = d.get("audit", {}) or {}

    # --- salary (informational: taxable = gross - exempt - std deduction) ---
    gross = sal.get("gross_17_1", 0) or 0
    std_ded = sal.get("standard_deduction", 75000) or 0
    exempt10 = sal.get("leave_encashment_exempt_10_10AA", 0) or 0
    salary_taxable = gross - exempt10 - std_ded

    # --- profession 44ADA: presumptive is AT LEAST 50% (round up) ---
    receipts = prof.get("gross_receipts", 0) or 0
    presumptive = prof.get("presumptive_income") or math.ceil(receipts / 2)

    # --- F&O / commodity business ---
    fno_pl = fno.get("net_pl", 0) or 0
    fno_charges = fno.get("charges", 0) or 0
    commodity = fno.get("commodity_net", 0) or 0
    trading_net = fno_pl - fno_charges + commodity

    # --- depreciation: per block, dep = round(wdv_open * rate%), close = open-dep ---
    blocks = []
    by_rate: dict[int, dict] = {}
    for blk in dep.get("blocks", []) or []:
        rate = int(blk["rate"])
        wdv_open = blk.get("wdv_open", 0) or 0
        amt = round(wdv_open * rate / 100)
        close = wdv_open - amt
        rec = {"name": blk.get("name", f"Block@{rate}%"), "rate": rate,
               "wdv_open": wdv_open, "dep": amt, "wdv_close": close}
        blocks.append(rec)
        agg = by_rate.setdefault(rate, {"wdv_open": 0, "dep": 0, "wdv_close": 0})
        agg["wdv_open"] += wdv_open
        agg["dep"] += amt
        agg["wdv_close"] += close
    dep_total = sum(b["dep"] for b in blocks)

    # --- net PGBP = 44ADA presumptive + regular P&L result (loss) - depreciation ---
    reg_pl = commodity - abs(fno_pl) - fno_charges - dep_total
    pgbp_net = presumptive + reg_pl

    # --- capital gains 112A (equity/EOF LTCG; FY25-26 => all at 12.5% "AE") ---
    cg_sale = cg.get("sale_value", 0) or 0
    cg_cost = cg.get("cost", 0) or 0
    ltcg = cg_sale - cg_cost
    cg_quarter = QUARTER_KEYS.get(str(cg.get("gain_quarter", "q4")).lower(),
                                  QUARTER_KEYS["q4"])

    # --- other sources ---
    int_savings = os_.get("savings_interest", 0) or 0
    dividend = os_.get("dividend", 0) or 0
    os_total = int_savings + dividend

    return SimpleNamespace(
        PAN=tp["pan"], AY=str(tp["assessment_year"]),
        BUS_COMMENCEMENT_DATE=tp.get("business_commencement_date"),
        SECONDARY_ADD=_yn(tp.get("secondary_address_same_as_primary", True)),
        # salary (informational)
        SALARY_GROSS=gross, STD_DED=std_ded, EXEMPT_10_10AA=exempt10,
        SALARY_TAXABLE=salary_taxable, TDS_SALARY=sal.get("tds", 0) or 0,
        EMPLOYER_NAME=sal.get("employer_name"), EMPLOYER_TAN=sal.get("employer_tan"),
        # profession
        PROF_RECEIPTS=receipts, PROF_PRESUMPTIVE=presumptive,
        PROF_BUSINESSES=[{"name": b["name"], "code": str(b["code"])}
                         for b in prof.get("businesses", []) or []],
        # F&O
        FNO_NET_PL=fno_pl, FNO_NET_PL_ABS=abs(fno_pl), FNO_CHARGES=fno_charges,
        COMMODITY_NET=commodity, TRADING_NET_LOSS=trading_net,
        FNO_TURNOVER=fno.get("turnover", 0) or 0,
        FNO_NOB_CODE=str((fno.get("nature") or {}).get("code", "")),
        FNO_NOB_DESC=(fno.get("nature") or {}).get("desc", ""),
        # depreciation
        DEP_BLOCKS=blocks, DEP_BY_RATE=by_rate, DEP_TOTAL=dep_total,
        # PGBP
        PGBP_NET=pgbp_net,
        # capital gains
        LTCG_112A_SALE=cg_sale, LTCG_112A_COST=cg_cost, LTCG_112A=ltcg,
        LTCG_112A_QUARTER=cg_quarter,
        # other sources
        INT_SAVINGS=int_savings, DIVIDEND=dividend, OS_TOTAL=os_total,
        # brought-forward loss
        BF_BUS_LOSS=bf.get("amount", 0) or 0,
        BF_BUS_LOSS_ORIGIN_AY=bf.get("origin_ay"),
        BF_BUS_LOSS_FILING_DATE=bf.get("return_filing_date"),
        # no-books balance sheet
        CLOSING_CASH_BANK_BAL=bs.get("cash_and_bank", 0) or 0,
        CLOSING_SUNDRY_DEBTORS=bs.get("sundry_debtors", 0) or 0,
        CLOSING_SUNDRY_CREDITORS=bs.get("sundry_creditors", 0) or 0,
        CLOSING_STOCK_IN_TRADE=bs.get("stock_in_trade", 0) or 0,
        # banks
        BANKS=[{"account_no": str(b["account_no"]), "ifsc": b["ifsc"],
                "name": b["name"], "type": b.get("type", "SB"),
                "refund": bool(b.get("refund"))} for b in d.get("banks", []) or []],
        # audit
        AUDIT_44AA=_yn(audit.get("liable_44AA")),
        AUDIT_44AB=_yn(audit.get("liable_44AB")),
        AUDIT_92E=_yn(audit.get("liable_92E")),
        AUDIT_INC_DCLRD_ONLY_PRESUMPTIVE=_yn(audit.get("income_declared_only_presumptive")),
        TURNOVER_RANGE=audit.get("turnover_range", "Upto10CR"),
        CASH_RECEIPTS_PCT=audit.get("cash_receipts_pct", "Upto5Per"),
        CASH_PAYMENTS_PCT=audit.get("cash_payments_pct", "Upto5Per"),
    )


def load_figures(path=None) -> SimpleNamespace:
    """Convenience: load + validate + resolve in one call."""
    return resolve(load(path))
