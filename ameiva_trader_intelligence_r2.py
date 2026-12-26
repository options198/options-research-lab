"""R2 independent market-data hypotheses. No trader claims are training labels."""
from math import isfinite
from statistics import median
from astronaut_outlier_fingerprint_r2 import fingerprint

REGISTRY = {
    "smartertrader": ("P0", "catalyst_expectations", "premium_residual", "https://x.com/smartertrader"),
    "oexcapital101": ("P1", "index_regime", "holding_cost", "https://x.com/oexcapital101"),
    "korinek_trades": ("P1", "sweep_reclaim", "demand_distance", "https://x.com/korinek_trades"),
    "MentoviaX": ("P0", "sector_transmission", "fundamental_surprise", "https://x.com/MentoviaX"),
    "BenBSP": ("P1", "level_rejection", "contract_selection", "https://x.com/BenBSP"),
    "ProblemSniper": ("P0", "weekly_breakout", "premium_asymmetry", "https://x.com/ProblemSniper"),
    "enrichtrades": ("P1", "recent_relative_strength", "momentum_compression", "https://x.com/enrichtrades"),
    "GAndersonTrades": ("P1", "failed_breakout", "sweep_reclaim", "https://x.com/GAndersonTrades"),
    "kpak82": ("P1", "retest_rejection", "staged_exit", "https://x.com/kpak82"),
    "The_RockTrading": ("P1", "market_regime", "abstention", "https://x.com/The_RockTrading"),
    "shentrades": ("P0", "index_reversal", "versioned_0dte_benchmark", "https://x.com/shentrades"),
    "OptionsPro101": ("P1", "macro_surprise", "gap_regime", "https://x.com/OptionsPro101"),
    "BreadWinneh": ("P1", "conditional_trigger", "target_policy", "https://x.com/BreadWinneh"),
    "jtsla4": ("P0", "positioning_proxy", "trend_support", "https://x.com/jtsla4"),
}

def number(v):
    try:
        if isinstance(v, bool): return None
        x = float(v)
        return x if isfinite(x) else None
    except (ValueError, TypeError, OverflowError):
        return None

def eligible(row):
    return (row.get("fresh") is True and row.get("session_class") == "REGULAR"
            and row.get("current_session") == "REGULAR" and bool(row.get("bar_end_at")))

def analyze(market):
    """Descriptive watch hypotheses only, not probability, alpha or execution.
    Exact completed bar alignment; no stale benchmark substitution.
    Daily returns are percentage points; recent differences use matching windows.
    """
    allrows = market.get("rows", [])
    counts = {}
    for r in allrows:
        key = r.get("ticker")
        counts[key] = counts.get(key, 0) + 1
    rows = {r["ticker"]:r for r in allrows if r.get("ticker") and counts[r["ticker"]]==1 and eligible(r)}
    output = []
    for sym,r in sorted(rows.items()):
        if r.get("sector") in ("MACRO","MARKET"): continue
        bench = "SMH" if r.get("sector") in ("SEMIS","SEMI_EQUIPMENT") or sym in ("NVDA","AVGO") else "QQQ"
        b=rows.get(bench)
        aligned = bool(b and r["bar_end_at"]==b["bar_end_at"])
        def rel(key):
            x=number(r.get(key)); y=number(b.get(key)) if aligned else None
            return x-y if x is not None and y is not None else None
        daily, short, medium = (rel(k) for k in ("change","momentum_5m_pct","momentum_15m_pct"))
        price,vwap,lo,hi = (number(r.get(k)) for k in ("price","vwap_est","opening_low","opening_high"))
        m5,m15 = (number(r.get(k)) for k in ("momentum_5m_pct","momentum_15m_pct"))
        missing=[]
        if not aligned: missing.append("aligned_sector_benchmark")
        if any(x is None for x in (daily,short,medium,m5,m15)): missing.append("multi_horizon_returns")
        if any(x is None or x<=0 for x in (price,vwap,lo,hi)) or (lo is not None and hi is not None and lo>hi):
            missing.append("valid_price_vwap_opening_range")
        # The legacy input does not prove that the underlying minute sequence was contiguous.
        # These are descriptive conditions, not actual trade entry rules.
        label="WAIT_DATA"
        if not missing:
            if price < min(vwap,lo) and m5<0 and m15<0 and short<0 and medium<0:
                label="GAP_STRENGTH_FADING" if daily>0 else "BEARISH_CONTINUATION_RESEARCH"
            elif price > max(vwap,hi) and m5>0 and m15>0 and short>0 and medium>0:
                label="GAP_WEAKNESS_RECOVERING" if daily<0 else "BULLISH_CONTINUATION_RESEARCH"
            else: label="MIXED_OR_NO_SETUP"
        output.append({"ticker":sym,"benchmark":bench,"bar_end_at":r["bar_end_at"],
                       "relative_daily_pp":daily,"relative_5m_pp":short,"relative_15m_pp":medium,
                       "hypothesis":label,"legacy_screen":r.get("signal"),"missing":missing,
                       "decision":"PASS","probability":None,"expected_value":None})
    report = {"status":"DESCRIPTIVE_HYPOTHESES" if output else "MISSING_FRESH_REGULAR_BARS",
            "registry_accounts":len(REGISTRY),"validated_trader_models":0,"rows":output,
            "limitations":["Vendor bars and supplied returns are unverified; contiguous paths not established.",
              "No social claims used as model labels; no independent alpha validation.",
              "Catalyst expectations, real options quotes and calibrated EV require canonical evidence."],
            "decision":"PASS","execution_authorized":False}

    # Additive opt-in research input. Legacy callers and output are unchanged.
    if "outlier_snapshots" in market:
        snapshots=market["outlier_snapshots"]
        if isinstance(snapshots,list) and len(snapshots)<=100:
            report["outlier_fingerprints"]=[fingerprint(s) for s in snapshots]
        else:
            report["outlier_fingerprints"]=[]
            report["outlier_input_error"]="invalid or oversized snapshot list"
    return report
