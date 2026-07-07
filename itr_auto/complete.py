"""Schema + business-rule fixes for the ITR-3 JSON.

These are the non-obvious corrections that make the return pass the portal's
"Proceed to Validate" (each maps to a real blocking error we hit — see
docs/ISSUES_AND_FIXES.md). They run after the overlays in build_payload.
"""
from __future__ import annotations

INVALID_NATURE_DESC = {"NA", "", None}


def fix_stock_valuation(itr3, F):
    """PARTA_OI: method-of-valuation codes are STRING enums, not integers."""
    m = itr3.get("PARTA_OI", {}).get("MethodOfValClgStk")
    if isinstance(m, dict):
        for k in ("ValRawMaterial", "ValFinishedGoods"):
            if k in m and not isinstance(m[k], str):
                m[k] = str(m[k])


def fix_salary(itr3, F):
    """ScheduleS: employer-type enum + drop empty 'NA' perquisite rows."""
    for s in itr3.get("ScheduleS", {}).get("Salaries", []) or []:
        if not s.get("NatureOfEmployment"):
            s["NatureOfEmployment"] = "OTH"           # private-sector employer
        sd = s.get("Salarys", {})
        for key in ("NatureOfSalary", "NatureOfPerquisites", "NatureOfProfitInLieuOfSalary"):
            node = sd.get(key)
            if isinstance(node, dict) and isinstance(node.get("OthersIncDtls"), list):
                node["OthersIncDtls"] = [
                    d for d in node["OthersIncDtls"]
                    if d.get("NatureDesc") not in INVALID_NATURE_DESC or d.get("OthAmount")]


def fix_audit_info(itr3, F):
    """PartA_GEN2: cash receipts/payments % (supports the no-audit stance)."""
    ai = itr3.get("PartA_GEN2", {}).get("AuditInfo")
    if isinstance(ai, dict):
        ai.setdefault("AgrOFAllAmtsRcvd", F.CASH_RECEIPTS_PCT)
        ai.setdefault("AgrOFAllPayMade", F.CASH_PAYMENTS_PCT)


def fix_secondary_address(itr3, F):
    """PartA_GEN1.SecondaryAdd asks 'is the secondary address the same as primary?'
    'Y' => no separate address needed. 'N' => a full AlternateAddress becomes
    mandatory. With a single address the truthful answer is 'Y'."""
    pi = itr3.get("PartA_GEN1", {}).get("PersonalInfo")
    if isinstance(pi, dict):
        pi["SecondaryAdd"] = F.SECONDARY_ADD
        if F.SECONDARY_ADD == "Y":
            pi.pop("AlternateAddress", None)


def fix_filing_status_general(itr3, F):
    """PartA_GEN1.FilingStatus: the mandatory 'General information' questions the
    portal's UI enforces but the API validate does NOT. A base draft captured the
    instant you start a return has these blank, so the website's 'Proceed to
    Validate' throws 'please select' errors. Fill sensible, regime-correct defaults:

      * ItrFilingDueDate           — A(19)(ai) due-date dropdown (non-audit 139(1))
      * ConditionsResStatus '1'    — resident & ordinarily resident
      * PortugeseCC5A 'N'          — not governed by the Portuguese Civil Code (5A)
      * Form10IEAEarlierAYOldRegime / F10IEACurrAYOldRegime 'N' — staying in the
        DEFAULT NEW regime (Form 10IEA is filed only to OPT the OLD regime).
    """
    fs = itr3.get("PartA_GEN1", {}).get("FilingStatus")
    if not isinstance(fs, dict):
        return
    # Non-audit s.139(1) due date for the AY (portal dropdown value). AY26-27 = 31-Aug-2026.
    due = {"2026": "2026-08-31"}.get(str(F.AY), f"{F.AY}-07-31")
    fs.setdefault("ItrFilingDueDate", due)
    if not fs.get("ConditionsResStatus"):
        fs["ConditionsResStatus"] = "1"
    if not fs.get("PortugeseCC5A"):        # hers arrives as "" -> set to "N"
        fs["PortugeseCC5A"] = "N"
    fs.setdefault("Form10IEAEarlierAYOldRegime", "N")
    fs.setdefault("F10IEACurrAYOldRegime", "N")


def fix_business_commencement(itr3, F):
    """PartA_GEN1: date of commencement is required once there's business income."""
    pi = itr3.get("PartA_GEN1", {}).get("PersonalInfo")
    if isinstance(pi, dict) and F.BUS_COMMENCEMENT_DATE and not pi.get("DateofBusCommencement"):
        pi["DateofBusCommencement"] = F.BUS_COMMENCEMENT_DATE


def fix_no_books_bs(itr3, F):
    """PARTA_BS 'no books of accounts' block. Its 4 amount fields are mandatory once
    there is presumptive income, BUT the AY26 generator PRUNES an all-zero block —
    which then trips the presumptive-income consistency check. So cash+bank MUST be
    > 0. Pure disclosure; no effect on taxable income."""
    bs = itr3.get("PARTA_BS")
    if isinstance(bs, dict) and (F.PROF_RECEIPTS or F.FNO_NET_PL_ABS):
        bs["NoBooksOfAccBS"] = {
            "TotSundryDbtAmt": F.CLOSING_SUNDRY_DEBTORS,
            "TotSundryCrdAmt": F.CLOSING_SUNDRY_CREDITORS,
            "TotStkInTradAmt": F.CLOSING_STOCK_IN_TRADE,
            "CashBalAmt": F.CLOSING_CASH_BANK_BAL,
        }


def fix_dividend_quarterly(itr3, F):
    """ScheduleOS: dividend needs a quarter-wise split (for 234C). Without receipt
    dates we place it in Q1 (no tax/interest impact for small amounts)."""
    os_ = itr3.get("ScheduleOS")
    if not isinstance(os_, dict):
        return
    div = (os_.get("IncOthThanOwnRaceHorse") or {}).get("DividendGross") or 0
    if div:
        os_["DividendIncUs115BBDA"] = {"DateRange": {
            "Upto15Of6": div, "Up16Of6To15Of9": 0, "Up16Of9To15Of12": 0,
            "Up16Of12To15Of3": 0, "Up16Of3To31Of3": 0}}


def fix_leave_encashment_allowance(itr3, F):
    """ScheduleS: the 10(10AA) leave-encashment exemption applies only ON RETIREMENT;
    while still employed it is fully taxable, so the portal blocks it. Zero the
    exempt-allowance breakup so the exemption becomes 0."""
    s = itr3.get("ScheduleS")
    if not isinstance(s, dict):
        return
    dtls = (s.get("AllwncExemptUs10") or {}).get("AllwncExemptUs10Dtls")
    if isinstance(dtls, list):
        for d in dtls:
            d["SalOthAmount"] = 0
    if s.get("AllwncExtentExemptUs10"):
        s["AllwncExtentExemptUs10"] = 0


FIXERS = [fix_stock_valuation, fix_salary, fix_audit_info, fix_secondary_address,
          fix_filing_status_general, fix_business_commencement, fix_no_books_bs,
          fix_dividend_quarterly, fix_leave_encashment_allowance]


def apply_fixes(complete_json, F):
    itr3 = complete_json["ITR"]["ITR3"]
    for fn in FIXERS:
        fn(itr3, F)
    return complete_json
