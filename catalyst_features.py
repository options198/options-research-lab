"""Independent event/valuation research features. Not a trading signal."""
from math import isfinite

def revision_features(*, old_eps, new_eps, multiple, spot_before, spot_now):
    """All inputs must have been available at decision time; multiples are assumptions."""
    values = (old_eps, new_eps, multiple, spot_before, spot_now)
    if not all(isfinite(x) and x > 0 for x in values):
        raise ValueError("positive finite inputs required")
    old_value, new_value = old_eps * multiple, new_eps * multiple
    if not all(isfinite(x) for x in (old_value, new_value)):
        raise ValueError("valuation overflow")
    result = {
        "eps_revision": new_eps / old_eps - 1,
        "valuation_change": new_value / old_value - 1,
        "stock_reaction": spot_now / spot_before - 1,
        "remaining_valuation_gap": new_value / spot_now - 1,
        "assumed_fair_value": new_value,
    }
    if not all(isfinite(x) for x in result.values()):
        raise ValueError("feature overflow")
    return result

def expiry_break_even(*, strike, ask, side, round_trip_cost=1.30):
    """Standard 100-share long option, expiry intrinsic value only; not a forecast."""
    if not all(isfinite(x) and x >= 0 for x in (strike, ask, round_trip_cost)) or strike <= 0 or ask <= 0:
        raise ValueError("invalid premium, strike or costs")
    debit = ask + round_trip_cost / 100
    if side == "call":
        return strike + debit
    if side == "put":
        return strike - debit
    raise ValueError("side must be call or put")
