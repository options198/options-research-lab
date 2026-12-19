"""Private terminal presentation adapter. Never promotes an observation into a trade."""
from collections import Counter
from datetime import timedelta
from math import isfinite
from urllib.parse import urlsplit
from ameiva_integrity import stamp, option_quote_integrity, session_class, ET
from ameiva_news_relevance_r17 import mentions,aggregate,clean

def finite(x):
    return isinstance(x,(int,float)) and not isinstance(x,bool) and isfinite(x)

def catalyst_tag(title):
    t=title.lower()
    for label,terms in (
        ("EARNINGS / GUIDANCE",("earnings","guidance","revenue forecast","quarterly results")),
        ("FINANCING",("financing","debt offering","credit facility","capital raise")),
        ("REGULATORY",("export control","regulator","antitrust","fda","sec investigation")),
        ("BUSINESS DEVELOPMENT",("contract","partnership","acquisition","merger","capacity")),
        ("ANALYST UPDATE",("price target","upgrade","downgrade","analyst"))):
        if any(x in t for x in terms):return label
    return "GENERAL NEWS"

def news_for(history,at,symbol=None):
    out=[];seen=set()
    for r in history.get("headlines",[]):
        try:
            pub=stamp(r["published_at"]);title=r["headline"]
            if not isinstance(title,str) or not title.strip() or not at-timedelta(days=7)<=pub<=at:continue
            if symbol is not None and not mentions(title,symbol):continue
            key=clean(title)
            if key in seen:continue
            seen.add(key)
            url=r.get("url")
            if not isinstance(url,str) or urlsplit(url).scheme!="https" or not urlsplit(url).hostname:url=None
            out.append(dict(title=title[:400],published_at=pub.isoformat(),publisher=r.get("publisher"),
                            url=url,category=catalyst_tag(title),status="UNVERIFIED_VENDOR_HEADLINE",relevance="TITLE_MENTION_ONLY" if symbol else "UNASSESSED"))
        except (ValueError,TypeError,KeyError):continue
    # Transparent relevance heuristic, not a learned impact or surprise estimate.
    weights={"EARNINGS / GUIDANCE":4,"FINANCING":3,"REGULATORY":3,"BUSINESS DEVELOPMENT":2,"ANALYST UPDATE":1,"GENERAL NEWS":0}
    for r in out:
        hours=(at-stamp(r["published_at"])).total_seconds()/3600
        r["research_priority"]=round(weights[r["category"]]+max(0,1-hours/24),3)
    return sorted(out,key=lambda r:(r["research_priority"],r["published_at"]),reverse=True)[:12]

def current_alerts(state,at):
    wrapper=(state.get("research") or {}).get("decision_packet") or {}
    packet=wrapper.get("result") or {}
    from ameiva_packet_freshness_r27 import classify
    if not classify(wrapper,at)["recent"] or packet.get("decision")!="PASS" or packet.get("live_authorized") is not False:return []
    try:
        decided=stamp(packet["decision_at"])
        if not 0<=(at-decided).total_seconds()<=5 or session_class(at)!="REGULAR":return []
    except (ValueError,TypeError,KeyError):return []
    out=[]
    for h,view in packet.get("horizons",{}).items():
        for c in view.get("contracts",[]):
            try:
                if c.get("passes_cross_model_review") is not True or c.get("passes_provisional_model_filters") is not True or c.get("decision")!="PASS":continue
                side=c["side"];review=view.get("model_review") or {}
                if review.get("status")!="DIRECTIONALLY_ALIGNED" or review.get("direction")!={"C":"UP","P":"DOWN"}.get(side):continue
                q=c["quote"];target=stamp(view["target_at"]);expiry=stamp(c["expires_at"])
                if q["contract_id"]!=c["contract_id"] or q["underlying"]!=packet["symbol"] or q["side"]!=side or q["strike"]!=c["strike"] or not at<target<expiry or str(q["expiry"])[:10]!=expiry.astimezone(ET).date().isoformat():continue
                if not option_quote_integrity(q,at)["metadata_valid"]:continue
                vals=[c[k] for k in ("modeled_net_ev","joint_stress_ev","full_premium_and_fees_at_risk")]
                if not all(finite(x) and x>0 for x in vals):continue
                expires=min(decided+timedelta(seconds=5),stamp(q["quote_at"])+timedelta(seconds=5),target)
                if expires<=at:continue
                out.append(dict(symbol=packet["symbol"],contract_id=c["contract_id"],side=side,strike=c["strike"],
                    expires_at=c["expires_at"],horizon=h,target_at=view["target_at"],bid=q["bid"],ask=q["ask"],
                    quote_at=q["quote_at"],decision_at=decided.isoformat(),source_id=q["source_id"],valid_until=expires.isoformat(),
                    modeled_net_ev=vals[0],joint_stress_ev=vals[1],full_risk=vals[2],matched_days=c.get("matched_days"),
                    rationale=["Canonical model filters passed","Directional model agreement","Positive modeled EV after declared stress costs"],
                    limitations=["Quote metadata accepted; feed not independently authenticated","Scenario weights uncalibrated; no verified profitability"],
                    status="EXAMINE_RESEARCH_ONLY",decision="PASS",execution_authorized=False))
            except (ValueError,TypeError,KeyError,AttributeError,OverflowError):continue
    return out

def build(state,asof):
    at=stamp(asof)
    market=state.get("market") or {};tape=state.get("tape") or {};history=state.get("historical_context") or {}
    symbols=history.get("symbols") or {};charts=tape.get("charts") or {}
    rows=market.get("rows") or [];counts=Counter(r.get("ticker") for r in rows)
    scan={r["ticker"]:r for r in rows if r.get("ticker") and counts[r["ticker"]]==1}
    thesis={r["ticker"]:r for r in tape.get("theses",[]) if r.get("ticker")}
    united={r["symbol"]:r for r in (tape.get("unified_market") or {}).get("rows",[]) if r.get("symbol")}
    dossiers={r["symbol"]:r for r in (state.get("dossier") or {}).get("hypothesis_review",[]) if r.get("symbol")}
    contract_rows=(state.get("contracts") or {}).get("rows",[])
    out={}
    for sym in sorted(set(scan)|set(symbols)|set(charts)|set(thesis)|{r["ticker"] for r in contract_rows if r.get("ticker")}):
        h=symbols.get(sym,{})
        out[sym]=dict(market=scan.get(sym),history={k:v for k,v in h.items() if k!="headlines"},
                      history_status=history.get("status"),history_captured_at=history.get("captured_at"),
                      chart=charts.get(sym),thesis=thesis.get(sym),relative=united.get(sym),countercase=dossiers.get(sym),
                      news=news_for(h,at,sym),unmatched_headlines=sum(1 for r in h.get("headlines",[]) if not mentions(r.get("headline"),sym)),contracts=[r for r in contract_rows if r.get("ticker")==sym][:100])
    return dict(schema="AMEIVA_DESK_R12",asof=at.isoformat(),market_session=state.get("market_session"),
                market_status=market.get("status"),market_snapshot_id=market.get("snapshot_id"),market_snapshot_asof=market.get("snapshot_asof"),market_coverage=market.get("coverage"),synchronized_breadth=market.get("synchronized_breadth"),quarantine=market.get("quarantine"),regime=(tape.get("unified_market") or {}).get("market_regime"),
                alerts=current_alerts(state,at),symbols=out,catalyst_feed=aggregate(out),contract_feed={"status":(state.get("contracts") or {}).get("status","MISSING"),"observations":len(contract_rows),"metadata_valid":(state.get("contracts") or {}).get("quote_metadata_valid_count",0),"canonical_packet":bool(((state.get("research") or {}).get("decision_packet") or {}).get("result"))},validation=state.get("forecast_validation") or {},
                blockers=(state.get("dossier") or {}).get("blockers",[]),filings=(state.get("news") or {}).get("records",[])[:30],
                decision="PASS",execution_authorized=False,independent_profitability=False)
