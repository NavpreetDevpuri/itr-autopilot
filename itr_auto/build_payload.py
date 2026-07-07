"""Build the save/wzrd request body from your YAML + a captured base draft.

Why a "base draft"? The portal pre-fills a lot for you (personal info, and your
salary / interest / dividend from AIS/TIS) the moment you start a return. Rather
than hand-write those hundreds of fields, we start from *your own* captured base
draft (private/base_draft.json — see docs/DOCUMENTS_NEEDED.md on how to grab it)
and overlay ONLY the computed figures from your YAML (business, F&O, depreciation,
capital gains, losses, banks, audit answers).

    private/base_draft.json  ─┐
    private/input.yaml  ──────┤ overlay + schema/business fixes
    data/confirmsch_catalog  ─┘
                 ▼
        out/payload.json  ──(save_draft.py)──▶ portal
"""
from __future__ import annotations

import copy
import datetime
import json
import pathlib

from . import complete, config, inputs

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = pathlib.Path(__file__).resolve().parent / "data"


# --------------------------------------------------------------------------- #
#  Overlays — each writes verified figures into the ITR-3 JSON                 #
# --------------------------------------------------------------------------- #
def apply_audit_and_nature(F, itr3):
    g2 = itr3.setdefault("PartA_GEN2", {})
    g2.setdefault("AuditInfo", {}).update({
        "LiableSec44AAflg": F.AUDIT_44AA, "LiableSec44ABflg": F.AUDIT_44AB,
        "LiableSec92Eflg": F.AUDIT_92E, "IncDclrdUs": F.AUDIT_INC_DCLRD_ONLY_PRESUMPTIVE,
        "TotalSalesExcOneCr": F.TURNOVER_RANGE, "AccountAuditFlag": "N",
    })
    if F.FNO_NOB_CODE:
        g2["NatOfBus"] = {"NatureOfBusiness": [
            {"Code": F.FNO_NOB_CODE, "Description": F.FNO_NOB_DESC}]}


def apply_banks(F, itr3):
    bank = itr3.setdefault("PartB_TTI", {}).setdefault("Refund", {}).setdefault("BankAccountDtls", {})
    accts = bank.setdefault("AddtnlBankDetails", [])
    have = {a.get("BankAccountNo") for a in accts}
    for b in F.BANKS:
        if b["account_no"] in have:
            continue
        accts.append({"IFSCCode": b["ifsc"], "BankName": b["name"],
                      "BankAccountNo": b["account_no"],
                      "UseForRefund": "true" if b["refund"] else "false",
                      "AccountType": b["type"]})
    bank["BankDtlsFlag"] = "Y"


def apply_parta_oi(itr3):
    oi = itr3.setdefault("PARTA_OI", {})
    oi["MethodOfAcct"] = "MERC"
    oi["ChangeInAcctMethFlg"] = "N"
    oi["ScheduleTPSAFlg"] = "N"
    # valuation-method codes are STRING enums ("1" = cost or market, whichever is lower)
    oi.setdefault("MethodOfValClgStk", {}).update(
        {"ValRawMaterial": "1", "ValFinishedGoods": "1", "ChngStockValMetFlg": "N"})


def apply_pl(F, itr3):
    """PARTA_PL: 44ADA profession receipts + F&O booked as P&L expense lines."""
    if not (F.PROF_RECEIPTS or F.FNO_NET_PL_ABS):
        return
    reg_pl = F.COMMODITY_NET - F.FNO_NET_PL_ABS - F.FNO_CHARGES - F.DEP_TOTAL
    pl = itr3.setdefault("PARTA_PL", {})
    if F.PROF_RECEIPTS:
        pl["PersumptiveInc44ADA"] = {
            "GrsReceipt": F.PROF_RECEIPTS, "GrsTrnOverBank44ADA": F.PROF_RECEIPTS,
            "GrsTotalTrnOverInCash44ADA": 0, "GrsTrnOverAnyOthMode44ADA": 0,
            "TotPersumptiveInc44ADA": F.PROF_PRESUMPTIVE,
        }
        pl["NatOfBus44ADA"] = [{"NameOfBusiness": b["name"], "CodeADA": b["code"]}
                               for b in F.PROF_BUSINESSES]
    debits = pl.setdefault("DebitsToPL", {})
    debits["OtherExpensesDtls"] = [
        {"ExpenseNature": "F&O loss (non-speculative)", "Amount": F.FNO_NET_PL_ABS},
        {"ExpenseNature": "Trading charges (brokerage/exch/STT/GST)", "Amount": F.FNO_CHARGES},
    ]
    debits["OtherExpenses"] = F.FNO_NET_PL_ABS + F.FNO_CHARGES
    debits["DepreciationAmort"] = F.DEP_TOTAL
    debits["PBIDTA"] = F.COMMODITY_NET - (F.FNO_NET_PL_ABS + F.FNO_CHARGES)
    debits["PBT"] = reg_pl
    credits = pl.setdefault("CreditsToPL", {})
    credits.setdefault("OthIncome", {})["MiscOthIncome"] = F.COMMODITY_NET
    credits["OthIncome"]["TotOthIncome"] = F.COMMODITY_NET
    credits["TotCreditsToPL"] = F.COMMODITY_NET
    pl["TaxProvAppr"] = {"ProfitAfterTax": reg_pl, "AmtAvlAppr": reg_pl, "ProprietorAccBalTrf": reg_pl}


def apply_bp(F, itr3):
    """ITR3ScheduleBP: net PGBP = 44ADA presumptive + regular P&L result (loss)."""
    if not (F.PROF_RECEIPTS or F.FNO_NET_PL_ABS):
        return
    reg_pl = F.COMMODITY_NET - F.FNO_NET_PL_ABS - F.FNO_CHARGES - F.DEP_TOTAL
    net = F.PROF_PRESUMPTIVE + reg_pl
    bp = itr3.setdefault("ITR3ScheduleBP", {})
    b = bp.setdefault("BusinessIncOthThanSpec", {})
    b["DeemedProfitBusUs"] = {"Section44ADA": F.PROF_PRESUMPTIVE, "TotDeemedProfitBusUs": F.PROF_PRESUMPTIVE}
    b.setdefault("ProfitLossInclRefrdSec", {})["ProfitLossUs44ADA"] = F.PROF_PRESUMPTIVE
    b["DepreciationAllowITAct32"] = {"DepreciationAllowUs32_1_ii": F.DEP_TOTAL, "TotDeprAllowITAct": F.DEP_TOTAL}
    b["DepreciationDebPLCosAct"] = F.DEP_TOTAL
    b["PLUs44sChapXIIG"] = F.PROF_PRESUMPTIVE
    b["ProfBfrTaxPL"] = net
    for k in ("BalancePLOthThanSpecBus", "AdjustedPLOthThanSpecBus",
              "AdjustPLAfterDeprOthSpecInc", "PLAftAdjDedBusOthThanSpec"):
        b[k] = reg_pl
    for k in ("NetPLAftAdjBusOthThanSpec", "IncomeOtherThanRule", "NetPLBusOthThanSpec7A7B7C"):
        b[k] = net
    bp["IncChrgUnHdProftGain"] = net


def apply_depreciation(F, itr3):
    if not F.DEP_BY_RATE:
        return
    dpm = itr3.setdefault("ScheduleDPM", {}).setdefault("PlantMachinery", {})
    for rate, agg in F.DEP_BY_RATE.items():
        dpm[f"Rate{rate}"] = {"DepreciationDetail": {
            "WDVFirstDay": agg["wdv_open"], "FullRateDeprAmt": agg["wdv_open"],
            "DepreciationAtFullRate": agg["dep"], "TotalDepreciation": agg["dep"],
            "NetAggregateDepreciation": agg["dep"], "WDVLastDay": agg["wdv_close"]}}
    dep = itr3.setdefault("ScheduleDEP", {}).setdefault("SummaryFromDeprSch", {})
    summary = {f"DeprBlockTot{rate}Percent": agg["dep"] for rate, agg in F.DEP_BY_RATE.items()}
    summary["TotPlntMach"] = F.DEP_TOTAL
    dep["PlantMachinerySummary"] = summary
    dep["TotalDepreciation"] = F.DEP_TOTAL


def apply_capital_gains(F, itr3):
    """LTCG u/s 112A (listed equity / equity MF).

    The portal computes the 112A gain from the per-scrip line items in
    ``Schedule112A.Schedule112ADtls`` — if that array is empty it renders the
    whole capital-gains schedule as 0. So we MUST emit at least one detail row.
    Grandfathering (FMV as on 31-Jan-2018) only applies to lots bought on/before
    31-Jan-2018; these were all bought later, so a single *consolidated* row is
    valid (ISIN "INNOTREQUIRD").

    IMPORTANT — AY 2026-27 schema change (this is why an API draft rendered 0):
    the entire FY 2025-26 is after 23-Jul-2024, so the portal **removed** the
    before/on-or-after-23-Jul split. Fields that existed last year now break the
    AY26 UI binding and must NOT be sent:
      * row:      ``ShareTransferredOnOrBefore``            (the old "1b" column)
      * summary:  ``Balance112ABE`` / ``Balance112AAE`` / ``TotalBalance112A``
      * Sch CG:   ``...TransferBE`` / ``...TransferAE`` / ``DeductionUs54F*``
    We mirror exactly what the portal itself stores after a CSV upload: a trimmed
    8-field summary, a 14-field row, and a 2-field ``SaleOfEquityShareUs112A``.
    """
    if not F.LTCG_112A_SALE:
        return
    sale, cost, gain = F.LTCG_112A_SALE, F.LTCG_112A_COST, F.LTCG_112A
    s = itr3.setdefault("Schedule112A", {})
    s.clear()   # drop any last-year fields inherited from the base draft
    s.update({
        "SaleValue112A": sale, "CostAcqWithoutIndx112A": cost, "AcquisitionCost112A": cost,
        "Deductions112A": cost, "Balance112A": gain,
        "LTCGBeforelowerB1B2112A": 0, "FairMktValueCapAst112A": 0, "ExpExclCnctTransfer112A": 0,
    })
    s["Schedule112ADtls"] = [{
        "ShareOnOrBefore": "AE",              # acquired after 31-Jan-2018 (no grandfathering)
        "ISINCode": "INNOTREQUIRD", "ShareUnitName": "CONSOLIDATED",
        "NumSharesUnits": 0, "SalePricePerShareUnit": 0,
        "TotSaleValue": sale, "CostAcqWithoutIndx": cost, "AcquisitionCost": cost,
        "LTCGBeforelower6and11": 0, "FairMktValuePerShareunit": 0,
        "TotFairMktValueCapAst": 0, "ExpExclCnctTransfer": 0,
        "TotalDeductions": cost, "Balance": gain,
    }]
    cg = itr3.setdefault("ScheduleCGFor23", {})
    lt = cg.setdefault("LongTermCapGain23", {})
    lt["SaleOfEquityShareUs112A"] = {"BalanceCG": gain, "CapgainonAssets": gain}
    lt["TotalLTCG"] = gain
    cg.setdefault("CurrYrLosses", {})["InLtcg12_5Per"] = {
        "CurrYearIncome": gain, "CurrYrCapGain": gain}
    cg["SumOfCGIncm"] = gain
    cg["TotScheduleCGFor23"] = gain
    # Quarter-wise accrual (drives 234C only; tax on this LTCG is nil within the
    # 1.25L exemption, so the quarter has no tax effect).
    date_range = {"Upto15Of6": 0, "Upto15Of9": 0, "Up16Of9To15Of12": 0,
                  "Up16Of12To15Of3": 0, "Up16Of3To31Of3": 0}
    date_range[F.LTCG_112A_QUARTER] = gain
    cg.setdefault("AccruOrRecOfCG", {})["LongTermUnder12_5Per"] = {"DateRange": date_range}


def apply_cfl_brought_forward(F, itr3):
    if not F.BF_BUS_LOSS:
        return
    cfl = itr3.setdefault("ScheduleCFL", {})
    row = cfl.setdefault("LossCFCurrentAssmntYear2025", {}).setdefault("CarryFwdLossDetail", {})
    if F.BF_BUS_LOSS_FILING_DATE:
        row["DateOfFiling"] = F.BF_BUS_LOSS_FILING_DATE
    row["BrtFwdBusLoss"] = F.BF_BUS_LOSS
    row["BusLossOthThanSpecLossCF"] = F.BF_BUS_LOSS
    cfl.setdefault("TotalOfBFLossesEarlierYrs", {}).setdefault("LossSummaryDetail", {})[
        "BusLossOthThanSpecLossCF"] = F.BF_BUS_LOSS


# --------------------------------------------------------------------------- #
#  Schedule selection (confirmSchJSON) — what the "Select Schedule" page shows #
# --------------------------------------------------------------------------- #
def _selected_schedules(F) -> set[str]:
    """Which schedules to select + confirm, based on what income the YAML has.
    (Mandatory schedules from the catalog are always kept selected too.)"""
    sel = {"PartAGen", "PartB_TI", "PartB_TTI", "ScheduleAMT", "ScheduleAMTC",
           "ScheduleVIA", "ScheduleIT"}
    if F.SALARY_GROSS:
        sel.add("ScheduleS")
    if F.TDS_SALARY:
        sel.add("ScheduleTDS1")
    if F.OS_TOTAL:
        sel |= {"ScheduleOS", "ScheduleSI"}
    if F.PROF_RECEIPTS or F.FNO_NET_PL_ABS:
        sel |= {"PARTA_BS", "PARTA_PL", "PARTA_OI", "ITR3ScheduleBP", "ITR3ScheduleUD"}
    if F.DEP_TOTAL:
        sel |= {"ScheduleDPM", "ScheduleDEP"}
    if F.LTCG_112A_SALE:
        sel |= {"ScheduleCGFor23", "Schedule112A"}
    if F.PGBP_NET < 0 or F.BF_BUS_LOSS:
        sel |= {"ScheduleCYLA", "ScheduleBFLA", "ScheduleCFL"}
    return sel


def build_confirmsch(F) -> dict:
    cs = json.loads((DATA / "confirmsch_catalog.json").read_text())
    cs["time"] = datetime.date.today().strftime("%a %b %d %Y")
    want = _selected_schedules(F)
    for cat in cs["scheduleSelection"]:
        for ch in cat["child"]:
            on = ch["scheduleId"] in want or ch.get("isMandatory")
            ch["isSelected"] = bool(on)
            ch["isConfirmed"] = bool(on)
        cat["TotalSelected"] = sum(1 for ch in cat["child"] if ch.get("isSelected"))
    return cs


def _header(F) -> dict:
    return {
        "formName": "ITR-3", "mimeType": "json", "entityType": "P", "entityNum": F.PAN,
        "ay": F.AY, "createdBy": F.PAN, "filingTypeCd": "O", "filingMode": "ON",
        "incomeTaxSecCd": 11, "formCode": "3", "submittedBy": "SLF",
        "confirmedFlag": "Y", "loggedInUserId": F.PAN,
    }


def build(F=None, base_path=None) -> dict:
    env = config.load_env()
    if F is None:
        F = inputs.load_figures(env["ITR_INPUT"])
    base_path = pathlib.Path(base_path or env["ITR_BASE_JSON"])
    if not base_path.exists():
        raise SystemExit(
            f"Base draft not found: {base_path}\n"
            "Capture your own once — see docs/DOCUMENTS_NEEDED.md ('Your base draft').")
    fj = json.loads(base_path.read_text())
    itr3 = fj["ITR"]["ITR3"]

    apply_audit_and_nature(F, itr3)
    apply_banks(F, itr3)
    apply_parta_oi(itr3)
    apply_pl(F, itr3)
    apply_bp(F, itr3)
    apply_depreciation(F, itr3)
    apply_capital_gains(F, itr3)
    apply_cfl_brought_forward(F, itr3)
    complete.apply_fixes(fj, F)   # schema + business-rule fixes (see complete.py)

    form_data = {"formJSON": fj, "confirmSchJSON": build_confirmsch(F)}
    return {"header": _header(F),
            "formData": json.dumps(form_data, separators=(",", ":")),
            "loggedInUserId": F.PAN}


def main():
    OUT = config.out_dir()
    F = inputs.load_figures(config.load_env()["ITR_INPUT"])
    body = build(F)
    (OUT / "payload.json").write_text(json.dumps(body, separators=(",", ":")))
    (OUT / "payload_pretty.json").write_text(
        json.dumps({**body, "formData": json.loads(body["formData"])}, indent=2, ensure_ascii=False))
    fd = json.loads(body["formData"])
    n_sel = sum(1 for c in fd["confirmSchJSON"]["scheduleSelection"]
                for ch in c["child"] if ch.get("isSelected"))
    print(f"Built out/payload.json ({len(body['formData']):,} bytes) — {n_sel} schedules selected")
    print(f"  PAN {F.PAN} · AY {F.AY}")
    print(f"  Salary taxable     : {F.SALARY_TAXABLE:,}")
    print(f"  44ADA receipts/50% : {F.PROF_RECEIPTS:,} / {F.PROF_PRESUMPTIVE:,}")
    print(f"  F&O + charges (exp): {F.FNO_NET_PL_ABS + F.FNO_CHARGES:,}")
    print(f"  Depreciation total : {F.DEP_TOTAL:,}")
    print(f"  Net PGBP           : {F.PGBP_NET:,}")
    print(f"  LTCG 112A          : {F.LTCG_112A:,}")
    print(f"  Brought-fwd loss   : {F.BF_BUS_LOSS:,}")
    print(f"  Banks              : {[b['account_no'] for b in F.BANKS]}")
    print("\nReview out/payload_pretty.json, then:  python -m itr_auto.cli --validate")


if __name__ == "__main__":
    main()
