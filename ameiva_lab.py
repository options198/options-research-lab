"""Point-in-time research diagnostics. No feeds, order routing or advisory output."""

from ameiva_integrity import stamp
from catalyst_engine import num, option_value
from volatility_intelligence import forecast_variance


def packet_label(wrapper, now):
    packet = (wrapper or {}).get("result") or {}
    kind = packet.get("data_kind")
    if kind not in ("PROSPECTIVE_RESEARCH", "HISTORICAL_RECONSTRUCTION", "SYNTHETIC"):
        return "UNKNOWN_OR_MISSING"
    if kind != "PROSPECTIVE_RESEARCH":
        return kind + "_ONLY"
    try:
        age = (stamp(now) - stamp(packet["decision_at"])).total_seconds()
    except (KeyError, TypeError, ValueError, OverflowError):
        return "INVALID_TIME"
    if age < 0:
        return "FUTURE_PACKET"
    if wrapper.get("cached") or age > 5:
        return "CACHED_STALE_RESEARCH"
    return "CURRENT_PROSPECTIVE_RESEARCH"


def missing_evidence(packet):
    """Keep analytical paths visible. Do not shortlist a model with missing inputs."""
    reasons = [s for s in packet.get("blockers", []) if s not in
               ("independent_validation_required", "no_live_or_paper_fill_authorization")]
    for key in ("expectations", "event", "outlook", "priced_in"):
        if (packet.get("questions") or {}).get(key, {}).get("status") != "METADATA_ACCEPTED":
            reasons.append("catalyst:" + key)
    return sorted(set(reasons))


def dated_variance(rows, decision_at, *, clock, symbol=None):
    """Recompute using the last known panel vintage, never backdate a prediction."""
    at = stamp(decision_at)
    if not rows or not clock.is_open(at):
        raise ValueError("regular decision and prior session history required")
    cutoff = max(stamp(r["available_at"]) for r in rows)
    if cutoff >= at or (symbol and rows[0]["symbol"] != symbol):
        raise ValueError("variance source date or symbol mismatch")
    result = forecast_variance(rows, cutoff, clock=clock)
    if result["target_session"] != at.date().isoformat():
        raise ValueError("variance forecast targets a different trading session")
    return dict(result, calculation="RECOMPUTED_FROM_PREOPEN_INPUTS",
                observation_cutoff=cutoff.isoformat(), intraday_decision=at.isoformat(),
                frozen_before_open=False)


def manual(body):
    """European continuous-carry approximation with intrinsic floor, calendar hours.
    Paid premium is a fill assumption, so never add entry slippage a second time.
    """
    def field(key, low, high):
        try:
            return num(body.get(key), low, high)
        except (ValueError, TypeError, OverflowError):
            raise ValueError("Invalid or missing " + key) from None

    side = body.get("side")
    if side not in ("C", "P"):
        raise ValueError("Select a call or put")
    spot, strike, target = (field(k, .01, 1e6) for k in ("spot", "strike", "target"))
    paid, spread = field("paid", .01, 1e5), field("spread", 0, 1e4)
    hours = field("hours", .01, 8760)
    iv = field("iv", 1, 500) / 100
    stress = iv - field("drop", 0, 499) / 100
    rate = field("rate", -10, 30) / 100
    qty = field("quantity", 1, 10000)
    if not qty.is_integer() or stress < .0099999:
        raise ValueError("Use whole contracts and a stressed IV of at least 1%")
    if side == "P" and paid >= strike:
        raise ValueError("Put premium must be below strike")
    sign = 1 if side == "C" else -1
    # Price may change with time even when spot and IV do not.
    fee, slip = .65, .02
    def scenario(elapsed, vol):
        remaining = (hours - elapsed) / 8760
        def pnl(price):
            mark = option_value(price, strike, remaining, vol, rate, 0, side)
            # At expiry use intrinsic and entry fee, with no assumed sale or exercise fee.
            exit_value = max(0., mark - spread/2 - slip) if remaining else mark
            return 100 * (exit_value - paid) - fee * (2 if remaining else 1)
        lo, hi = 0.000001, max(spot, strike, paid) * 4 + 1
        root = None
        if sign*pnl(lo) <= 0 <= sign*pnl(hi):
            for _ in range(50):
                mid = (lo+hi)/2
                if sign*pnl(mid) >= 0:
                    hi = mid
                else:
                    lo = mid
            root = (lo+hi)/2
        return {"required_spot":root,"target_net":round(pnl(target)*qty, 2),
                "unchanged_net":round(pnl(spot)*qty, 2)}

    grid = sorted({0., hours, *(h for h in (1, 4, 8, 24, 48, 72, 120, 168) if h < hours)})
    rows = [{"hours":h, "base":scenario(h, iv), "stress":scenario(h, stress)} for h in grid]
    positive = [r["hours"] for r in rows if r["stress"]["target_net"] > 0]
    return {"kind":"MANUAL_SCENARIO_ONLY", "decision":"PASS", "live_authorized":False,
            "probability":None, "premium":round(paid*100*qty, 2),
            "expiry_breakeven_before_fees":strike + sign*paid,
            "required_exit_bid":paid + slip + 2*fee/100,
            "last_positive_sample_hours":max(positive, default=None), "rows":rows}


def economics(packet):
    """Zero-EV premium holding the modeled exit distribution and spreads fixed."""
    for horizon, view in packet["horizons"].items():
        for card in view.get("contracts", []):
            ask = card["quote"]["ask"]
            card["zero_ev_premium"] = ask + card["modeled_net_ev"]/100
            card["stress_zero_ev_premium"] = ask + card["joint_stress_ev"]/100
            card["assessment"] = (
                "NONPOSITIVE_MODEL_EV" if card["modeled_net_ev"] <= 0 else
                "FAILS_STRESS" if card["joint_stress_ev"] <= 0 else
                "FILTERED" if not card["passes_provisional_model_filters"] else
                "INCOMPLETE_INPUTS" if missing_evidence(packet) else
                "POSITIVE_IN_MODEL_ONLY")
    return packet


def review_thesis(packet, tape, now):
    """Compare a frozen thesis with later completed bars. Never infer an intrabar stop."""
    result = []
    symbol = packet.get("symbol")
    chart = (tape.get("charts") or {}).get(symbol, {})
    thesis = next((t for t in tape.get("theses", []) if t.get("ticker")==symbol), {})
    for h, view in packet.get("horizons", {}).items():
        for card in view.get("contracts", []):
            why = []
            state = "NO_FRESH_CONFIRMATION"
            try:
                at, start, end = stamp(now), stamp(packet["decision_at"]), stamp(view["target_at"])
                if packet.get("data_kind") != "PROSPECTIVE_RESEARCH":
                    state = "REPLAY_ONLY"
                elif at >= end:
                    state = "HORIZON_ENDED"
                elif chart.get("signal_eligible") and start < stamp(chart["last_completed_at"]) <= at and (at-stamp(chart["last_completed_at"])).total_seconds()<=420:
                    direction = {"C":1,"P":-1}[card["side"]]
                    level = packet.get("opening_high" if direction==1 else "opening_low")
                    if level is not None and direction*(chart["spot"]-level) <= 0:
                        why.append("outside breakout condition no longer confirmed")
                    if chart.get("vwap_est") and direction*(chart["spot"]-chart["vwap_est"]) <= 0:
                        why.append("VWAP no longer confirms")
                    rs = thesis.get("relative_daily_pp")
                    if rs is not None and direction*rs <= 0:
                        why.append("relative strength opposes or is flat")
                    if direction*(chart.get("momentum_15m_pct") or 0) < 0:
                        why.append("15-minute momentum opposes direction")
                    if why:
                        state = "THESIS_WEAKENED"
                    elif all(x is not None for x in (rs, chart.get("vwap_est"), level, chart.get("momentum_15m_pct"))):
                        state = "NO_BREAK_OBSERVED"
            except (ValueError, TypeError, KeyError, OverflowError):
                state = "UNASSESSABLE"
            result.append({"contract":card.get("contract_id"),"horizon":h,"status":state,
                           "reasons":why,"target_at":view.get("target_at")})
    return result


def trace(root, body):
    """Read only local contract reports. Retrieval is weaker than exchange time."""
    import csv
    import re
    from datetime import date
    from pathlib import Path
    from zoneinfo import ZoneInfo
    try:
        symbol = body["symbol"].strip().upper()
        if not re.fullmatch(r"[A-Z][A-Z0-9.]{0,9}", symbol):
            raise ValueError
        side = body["side"]
        if side not in ("C","P"):
            raise ValueError
        strike = num(body["strike"], .01, 1e6)
        expiry = date.fromisoformat(body["expiry"])
        before = stamp(body["before"])
    except (AttributeError,KeyError,ValueError,TypeError,OverflowError):
        raise ValueError("Enter ticker, strike, C or P, expiry and an offset-aware cutoff") from None
    local = before.astimezone(ZoneInfo("America/Chicago"))
    data = Path(root)
    paths = sorted(p for prefix in ("ameiva","noesis")
                   for p in data.glob(prefix+"_contracts_*.csv") if not p.is_symlink() and p.is_file()
                   and (local.strftime("%Y%m%d") in p.name or local.strftime("%Y-%m-%d") in p.name
                        or before.strftime("%Y%m%d") in p.name))
    rows, skipped, unknown, later, total = [],0,0,0,0
    for path in paths[:1500]:
        try:
            size = path.stat().st_size
            if size>8_000_000 or total+size>60_000_000:
                skipped+=1
                continue
            total+=size
            with path.open(encoding="utf-8-sig",newline="") as f:
                for r in csv.DictReader(f):
                    if ((r.get("ticker") or r.get("underlying") or "").upper()!=symbol
                        or r.get("side")!=side or r.get("expiry","")[:10]!=expiry.isoformat()):
                        continue
                    if float(r["strike"])!=strike:
                        continue
                    try:
                        captured = stamp(r.get("retrieved_at") or r.get("captured_at"))
                    except (ValueError,TypeError,OverflowError):
                        unknown+=1
                        continue
                    if captured.astimezone(ZoneInfo("America/Chicago")).date()!=local.date():
                        continue
                    if captured>=before:
                        later+=1
                        continue
                    quote_time = r.get("quote_at") or r.get("quote_time")
                    timing="UNVERIFIED"
                    if quote_time and quote_time!="UNAVAILABLE":
                        try:
                            if stamp(quote_time)>captured:
                                unknown+=1
                                continue
                            timing="REPORTED_ONLY"
                        except (ValueError, TypeError, OverflowError):
                            unknown+=1
                            continue
                    rows.append(dict(file=path.name, recorded=captured.isoformat(), quote_time=timing,
                                     underlying=r.get("underlying_bar_price"),bar=r.get("underlying_bar_time"),
                                     bid=r.get("bid"),ask=r.get("ask"),spread_pct=r.get("spread_pct")))
        except (OSError, csv.Error,KeyError,ValueError,TypeError,UnicodeError):
            skipped+=1
    rows.sort(key=lambda r:r["recorded"],reverse=True)
    return dict(decision="PASS",status="LOCAL_RECORDS_ONLY",matches=len(rows),rows=rows[:20],
                later=later,unknown=unknown,skipped=skipped+max(0,len(paths)-1500),files=len(paths))
