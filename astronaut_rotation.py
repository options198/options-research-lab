"""Exploratory rotation across scanner groups. No forecasts or contract signals."""
from collections import defaultdict
from datetime import timedelta
from math import isfinite
from statistics import median

from ameiva_integrity import stamp, session_class
from ameiva_unified_r5 import snapshot


def windows(row):
    """Back out the earlier ten minutes from overlapping simple percentage returns."""
    last = float(row["momentum_5m_pct"])
    full = float(row["momentum_15m_pct"])
    if min(last, full) <= -100:
        raise ValueError("invalid equity return")
    early = (full - last) / (1 + last / 100)
    if not all(map(isfinite, (early, last, full))):
        raise ValueError("invalid window")
    return early, last


def rotation(market, asof):
    out = dict(status="WAIT_DATA", decision="PASS", execution_authorized=False,
               rows=[], probability=None, expected_value=None, benchmark="QQQ",
               limitation="Reported nested returns only. Group rotation is descriptive, timing and causality unverified.")
    try:
        report = snapshot(market, asof)
        if report["status"] != "DESCRIPTIVE":
            return dict(out, status=report["status"])
        end = stamp(report["bar_end_at"])
        if session_class(end - timedelta(minutes=15), 900) != "REGULAR":
            return dict(out, status="INCOMPLETE_OPENING_WINDOW")
        raw = {r["ticker"]: r for r in market["rows"]}
        base = windows(raw["QQQ"])
        groups = defaultdict(dict)
        for r in report["rows"]:
            sym, sector = r["symbol"], r["sector"]
            if sym in {"QQQ", "SPY", "SMH"} or not isinstance(sector,str) or not sector.strip():
                continue
            pair = windows(raw[sym])
            excess = tuple(a - b for a, b in zip(pair, base))
            if not all(map(isfinite, excess)):
                raise ValueError("invalid spread")
            groups[sector][sym] = excess
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
        return dict(out, status="INVALID_INPUT")

    out["bar_end_at"] = end.isoformat()
    out["coverage"] = {k: len(v) for k, v in sorted(groups.items())}
    eligible = {k: v for k, v in groups.items() if len(v) >= 3}
    if len(eligible) < 2:
        return dict(out, status="INSUFFICIENT_GROUPS")
    middle = {k: tuple(median(col) for col in zip(*v.values())) for k, v in eligible.items()}
    out["group_medians_pp"] = middle
    ranked = sorted(eligible, key=lambda k: middle[k][0], reverse=True)
    leader = ranked[0]
    if middle[leader][0] <= 0 or middle[leader][0] == middle[ranked[1]][0]:
        return dict(out, status="NO_CLEAR_EARLY_LEADER")
    out["early_leader"] = leader
    for group in ranked[1:]:
        peers = eligible[group]
        early, recent = middle[group]
        for sym, (before, now) in sorted(peers.items()):
            others = [v[1] for s, v in peers.items() if s != sym]
            count = sum(x > 0 for x in others)
            if now <= 0:
                label = "LAGGING_QQQ"
            elif count * 2 <= len(others):
                label = "LIMITED_PEER_SUPPORT"
            elif early > 0:
                label = "ALREADY_STRONG_GROUP"
            else:
                label = "BROAD_TURN"
            out["rows"].append(dict(symbol=sym, group=group, state=label,
                                    early_10m_pp=before, latest_5m_pp=now,
                                    early_resilience=before > 0 and before > early,
                                    positive_peers=count, peers=len(others)))
    return dict(out, status="DESCRIPTIVE")
