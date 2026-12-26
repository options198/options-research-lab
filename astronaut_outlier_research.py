"""Astronaut outlier research R1: claims are discovery only; matched replay is shadow only.

No live scoring/order path. Inputs are executable-quote proxies, not actual fills.
"""
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import argparse
import json
import math
import statistics

HYPOTHESES = {
    "H01": "Near-expiry nonlinear repricing vs longer expiry; compare same decision and target.",
    "H02": "Multi-session catalyst continuation vs matched non-catalyst controls.",
    "H03": "Low premium optionality vs adjacent strikes; include zero-bid outcomes.",
    "H04": "Expectation-versus-reaction shock, controlling for market and sector.",
    "H05": "Index downside acceleration conditional on breadth and volatility.",
    "H06": "Opening repricing conditional on overnight gap and liquidity.",
    "H07": "Exit policy: fixed horizon vs pre-frozen stop/target or partial-exit rule.",
}

def audit_claims(path):
    """Descriptive arithmetic only, never an estimator of trade success."""
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    seen = set()
    cases = []
    for c in doc["cases"]:
        if c["id"] in seen or c["evidence_status"] != "TRADER_REPORTED":
            raise ValueError("duplicate or incorrectly classified claim")
        seen.add(c["id"])
        a, b = c["entry_premium"], c["exit_premium"]
        if not all(isinstance(x, (int, float)) and math.isfinite(x) and x > 0 for x in (a, b)):
            raise ValueError("invalid reported premium")
        if c["right"] not in ("C", "P", None):
            raise ValueError("unknown side must remain null")
        parsed = [date.fromisoformat(c[k]) if c[k] else None for k in
                  ("entry_date", "exit_date", "expiry_date")]
        e, x, exp = parsed
        if e and x and exp and not e <= x <= exp:
            raise ValueError("invalid reported trade chronology")
        posted = date.fromisoformat(c["published_date"])
        if x and x > posted:
            raise ValueError("claim published before reported exit")
        tags = []
        if e and x:
            tags.append("H01" if e == x else "H02")
        if a < 1:
            tags.append("H03")
        if c["symbol"] in ("SPX", "NDX", "SPXW") and c["right"] == "P":
            tags.append("H05")
        if c["id"] == "NET-NEWS":
            tags.append("H04")
        if c["id"] == "MU-OPEN":
            tags.append("H06")
        cases.append({"id": c["id"], "reported_return_pct": round((b/a-1)*100, 2),
                      "reported_premium_multiple": round(b/a, 3),
                      "entry_dte_calendar": (exp-e).days if e and exp else None,
                      "holding_calendar_days": (x-e).days if x and e else None,
                      "hypotheses_to_test": tags,
                      "source": c["source"], "status": "DISCOVERY_ONLY"})
    top = [c for c in doc["cases"] if c["group"] == "annual_top10"]
    return {"status": "CLAIMS_ONLY_NOT_VALIDATION", "decision": "PASS",
            "execution_authorized": False, "claims": len(cases),
            "top10_calls": sum(c["right"] == "C" for c in top),
            "top10_puts": sum(c["right"] == "P" for c in top),
            "top10_same_day": sum(c["entry_date"] == c["exit_date"] for c in top),
            "top10_multi_day": sum(c["entry_date"] != c["exit_date"] for c in top),
            "top10_reported_profit": round(sum(c["reported_profit"] for c in top), 2),
            "cases": cases, "hypotheses": HYPOTHESES,
            "missing": ["complete opportunity denominator", "point-in-time underlying and catalyst data",
                        "independent option quotes, reference history and outcomes",
                        "frozen selection and matched losing controls"]}

@dataclass(frozen=True)
class ReplayLeg:
    # Pair constructor selects both legs before outcomes; exact target chosen ex ante.
    symbol: str
    contract_id: str
    right: str
    asof: datetime
    quote_at: datetime
    feature_at: datetime
    expiry: datetime
    target: datetime
    bid: float
    ask: float
    bid_size: int
    ask_size: int
    exit_bid: float | None
    exit_quote_at: datetime | None
    source: str
    session_validated: bool
    standard_contract: bool
    source_verified: bool

    def validate(self):
        stamps = (self.asof, self.quote_at, self.feature_at, self.expiry, self.target)
        if any(t.tzinfo is None or t.utcoffset() is None for t in stamps):
            raise ValueError("naive timestamp")
        if not (self.quote_at <= self.asof < self.target <= self.expiry and
                self.feature_at <= self.asof):
            raise ValueError("lookahead or invalid chronology")
        if self.asof-self.quote_at > timedelta(seconds=60) or self.asof-self.feature_at > timedelta(minutes=5):
            raise ValueError("stale entry data")
        if not self.symbol or not self.contract_id or self.right not in ("C", "P"):
            raise ValueError("invalid identity")
        if self.source not in ("opra", "synthetic") or not self.session_validated or not self.standard_contract:
            raise ValueError("unsupported source/session/deliverable")
        if self.source == "opra" and not self.source_verified:
            raise ValueError("verified historical source required")
        if not all(math.isfinite(v) for v in (self.bid,self.ask)) or not 0 < self.bid <= self.ask:
            raise ValueError("invalid entry quote")
        if min(self.bid_size,self.ask_size) < 1 or (self.ask-self.bid)/((self.ask+self.bid)/2) > .12:
            raise ValueError("illiquid entry")
        if (self.exit_bid is None) != (self.exit_quote_at is None):
            raise ValueError("inconsistent missing exit")
        if self.exit_bid is not None:
            if not math.isfinite(self.exit_bid) or self.exit_bid < 0:
                raise ValueError("invalid exit")
            if self.exit_quote_at.tzinfo is None or self.exit_quote_at.utcoffset() is None:
                raise ValueError("naive exit timestamp")
            if not (self.target <= self.exit_quote_at <= min(self.expiry,self.target+timedelta(seconds=5))):
                raise ValueError("exit not at prespecified target")

    def return_net(self, fee=0.65, slippage=.01):
        if self.exit_bid is None:
            return None
        entry = (self.ask+slippage)*100+fee
        # No bid is a conservative zero value, not proof there was a fill.
        exit_value = max(0, (self.exit_bid-slippage)*100-fee)
        return (exit_value-entry)/entry

@dataclass(frozen=True)
class MatchedPair:
    hypothesis: str
    candidate: ReplayLeg
    baseline: ReplayLeg

def evaluate_pairs(pairs, *, universe_complete=False, split_at=None, fee=.65, slippage=.01):
    """Paired candidate/baseline contrast on chronological holdout.
    
    Caller must freeze the candidate rule, baseline rule, eligible universe and
    target before seeing outcomes. This routine checks supplied timestamps and
    structure; it cannot authenticate vendor lineage or establish those facts.
    Missing outcomes block assessment rather than silently excluding failures.
    """
    if not (math.isfinite(fee) and math.isfinite(slippage) and fee >= 0 and slippage >= 0):
        raise ValueError("invalid cost")
    if split_at is None or split_at.tzinfo is None or split_at.utcoffset() is None:
        raise ValueError("explicit aware train/holdout boundary required")
    seen, sources, grouped = set(), set(), {}
    for p in pairs:
        if p.hypothesis not in ("H01", "H03"):
            raise ValueError("only same-decision contract contrast H01/H03 implemented")
        a,b = p.candidate,p.baseline
        a.validate(); b.validate()
        if a.asof < split_at or b.asof < split_at:
            raise ValueError("pre-holdout observation")
        # Contract-level alternatives: same underlying, side, decision, target.
        if (a.symbol,a.right,a.asof,a.target,a.source) != (b.symbol,b.right,b.asof,b.target,b.source):
            raise ValueError("unmatched pair")
        if a.contract_id == b.contract_id:
            raise ValueError("identical candidate and baseline")
        if p.hypothesis == "H01" and not a.expiry < b.expiry:
            raise ValueError("H01 requires shorter candidate expiry")
        if p.hypothesis == "H03" and not (a.expiry == b.expiry and a.ask < 1 <= b.ask):
            raise ValueError("H03 requires sub-dollar candidate and same-expiry >=$1 baseline")
        # One comparison per underlying/decision/hypothesis; prevent repeated chain rows.
        key=(p.hypothesis,a.symbol,a.asof)
        if key in seen:
            raise ValueError("duplicate comparison")
        seen.add(key); sources.add(a.source)
        grouped.setdefault(p.hypothesis,[]).append((a.return_net(fee,slippage),b.return_net(fee,slippage),a.asof.astimezone(timezone.utc).date()))
    if len(sources)>1:
        raise ValueError("never mix real and synthetic evidence")
    results={}
    for h, pairs_h in grouped.items():
        resolved=[(a,b,d) for a,b,d in pairs_h if a is not None and b is not None]
        missing=len(pairs_h)-len(resolved)
        # Equal weight each UTC decision day to mitigate repeated correlated comparisons.
        daily={}
        for a,b,d in resolved:
            daily.setdefault(d,[]).append(a-b)
        excess=[statistics.mean(x) for x in daily.values()]
        results[h]={"pairs":len(pairs_h),"resolved":len(resolved),"missing":missing,
                    "distinct_days":len(daily),
                    "candidate_mean_net_return":statistics.mean(a for a,b,d in resolved) if resolved else None,
                    "baseline_mean_net_return":statistics.mean(b for a,b,d in resolved) if resolved else None,
                    "day_weighted_paired_excess":statistics.mean(excess) if excess else None,
                    "candidate_total_loss_count":sum(a <= -1 for a,b,d in resolved),
                    "baseline_total_loss_count":sum(b <= -1 for a,b,d in resolved),
                    "status":"INCOMPLETE" if missing or not universe_complete else
                      ("SYNTHETIC_MECHANICS_ONLY" if sources=={"synthetic"} else "DESCRIPTIVE_HOLDOUT_ONLY")}
    return {"decision":"PASS","execution_authorized":False,"results":results,
            "source":next(iter(sources),None),"universe_complete_attested":universe_complete,
            "promotion_authorized":False,
            "status":"NO_DATA" if not results else "RESEARCH_ONLY"}

if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("claims",nargs="?",default="research/astronaut_outlier_cases_r1.json")
    print(json.dumps(audit_claims(parser.parse_args().claims),indent=2))
