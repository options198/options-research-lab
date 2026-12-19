"""Local descriptive evidence synthesis. Does not replace canonical catalyst reasoning."""
from noesis_chart_intelligence import analyze
from ameiva_trader_intelligence_r2 import analyze as trader_research
from statistics import median
from ameiva_unified_r5 import snapshot as unified_snapshot
import math


def num(v):
    try:
        x = float(v)
        return x if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None


def summarize(market, context, contracts, at):
    rows = {r["ticker"]: r for r in market.get("rows", [])
            if r.get("fresh") and r.get("session_class") == "REGULAR" and r.get("sector") != "MACRO"}
    groups = {}
    for r in rows.values():
        if r["sector"] != "MARKET":
            groups.setdefault(r["sector"], []).append(r)
    breadth = []
    for sector, rs in sorted(groups.items()):
        changes = [x for r in rs if (x := num(r.get("change"))) is not None]
        valid = [(p, v) for r in rs if (p := num(r.get("price"))) is not None
                 and (v := num(r.get("vwap_est"))) is not None and v > 0]
        breadth.append(dict(
            sector=sector, observed=len(rs), positive=sum(x > 0 for x in changes),
            median_change_pct=median(changes) if changes else None,
            above_vwap=sum(p > v for p, v in valid), vwap_eligible=len(valid),
        ))
    charts = {}
    for sym, chart in context.get("charts", {}).items():
        try:
            charts[sym] = analyze(chart.get("bars", []), at)
        except (KeyError, TypeError, ValueError, OverflowError):
            charts[sym] = {"status": "PASS", "reason": "invalid chart input", "bars": [],
                           "signal_eligible": False, "execution_authorized": False}
    theses = []
    for sym, r in sorted(rows.items()):
        if r["sector"] == "MARKET":
            continue
        chart = charts.get(sym, {})
        hist = context.get("symbols", {}).get(sym, {}) if context.get("status") == "DESCRIPTIVE_UNVERIFIED" else {}
        bench = "SMH" if r["sector"] in ("SEMIS", "SEMI_EQUIPMENT") or sym in ("NVDA", "AVGO") else "QQQ"
        benchmark = rows.get(bench)
        relative = None
        aligned = bool(
            benchmark and benchmark.get("session_class") == "REGULAR" and
            r.get("session_class") == "REGULAR" and
            r.get("bar_end_at") and r.get("bar_end_at") == benchmark.get("bar_end_at")
        )
        if aligned:
            x, y = num(r.get("change")), num(benchmark.get("change"))
            if x is not None and y is not None:
                relative = x - y
        screen = r.get("signal")
        contradictions = []
        if screen in ("BULLISH_WATCH", "BEARISH_WATCH"):
            if relative is not None and ((screen == "BULLISH_WATCH" and relative <= 0) or
                                         (screen == "BEARISH_WATCH" and relative >= 0)):
                contradictions.append("aligned benchmark relative performance disagrees")
            if chart.get("signal_eligible") is True:
                expected = "ABOVE_RANGE_AND_VWAP" if screen == "BULLISH_WATCH" else "BELOW_RANGE_AND_VWAP"
                if chart.get("structure") != expected:
                    contradictions.append("regular-session five-minute chart structure disagrees")
        missing = [
            "independently verified quotes",
            "point-in-time expectations and catalyst surprise",
            "validated historical analogs and calibrated probabilities",
        ]
        if not hist:
            missing.append("fresh descriptive historical context")
        if chart.get("status") != "DESCRIPTIVE":
            missing.append("fresh contiguous five-minute bars")
        elif chart.get("signal_eligible") is not True:
            missing.append("active regular-session chart confirmation; closed-session chart is context only")
        if not aligned:
            missing.append("same-timestamp regular-session benchmark alignment")
        if not contracts.get("report_recent"):
            missing.append("recent options report file")
        theses.append(dict(
            ticker=sym, screen=screen, benchmark=bench, benchmark_aligned=aligned,
            benchmark_bar_end_at=benchmark.get("bar_end_at") if aligned else None,
            relative_daily_pp=relative, chart_structure=chart.get("structure"),
            chart_signal_eligible=chart.get("signal_eligible", False),
            historical_20d_pct=hist.get("returns_pct", {}).get("20"),
            headlines_reported=len(hist.get("headlines", [])),
            contradictions=contradictions, missing=missing,
            decision="PASS", expected_value=None,
        ))
    return {
        "status": "DESCRIPTIVE_RESEARCH_ONLY",
        "sector_breadth": breadth, "charts": charts, "theses": theses,
        "trader_intelligence": trader_research(market),
        "unified_market": unified_snapshot(market,at),
        "execution_authorized": False,
        "limitations": [
            "Breadth includes only scanner-universe rows with fresh regular-session timestamps.",
            "Relative performance requires exact same completed regular-session bar-end timestamps.",
            "Chart structure is used as a current signal only during the regular session.",
        ],
    }
