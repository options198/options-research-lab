"""Ameiva opportunity desk: separate canonical research candidates from watchlists and raw quotes."""
import ameiva_lab
from ameiva_integrity import option_quote_integrity


def build(market,tape,contracts,research,asof=None):
    packet=research.get("decision_packet",{}).get("result") or {}
    data_kind=packet.get("data_kind","")
    decision_at=packet.get("decision_at")
    asof_value=asof or decision_at
    packet_age=None
    try:
        from datetime import datetime, timezone
        current=datetime.fromisoformat(str(asof_value).replace("Z","+00:00"))
        decision=datetime.fromisoformat(str(decision_at).replace("Z","+00:00"))
        packet_age=(current-decision).total_seconds()
    except (ValueError,TypeError):
        packet_age=None
    packet_fresh=ameiva_lab.packet_label(research.get("decision_packet"),asof_value)=="CURRENT_PROSPECTIVE_RESEARCH"
    allowed=packet_fresh and not ameiva_lab.missing_evidence(packet)
    candidates=[]
    rejected=0
    for horizon,view in (packet.get("horizons") or {}).items():
        rejected+=len(view.get("rejected",[]))
        for c in view.get("contracts",[]):
            if not allowed or c.get("passes_provisional_model_filters") is not True or c.get("decision")!="PASS":
                rejected+=1
                continue
            q=c.get("quote") or {}
            quote_gate=option_quote_integrity(q,asof_value) if q and asof_value else {
                "status":"MISSING_QUOTE_CONTEXT","metadata_valid":False,"independently_authenticated":False,
                "execution_authorized":False,"quote_age_seconds":None,"spread_pct":None}
            if packet_fresh and not quote_gate.get("metadata_valid"):
                rejected+=1
                continue
            candidates.append({
                "symbol":packet.get("symbol"),"contract_id":c.get("contract_id"),
                "horizon":str(horizon),"target_at":view.get("target_at"),
                "data_kind":data_kind,
                "candidate_type":("PROSPECTIVE_RESEARCH" if packet_fresh else "CACHED_STALE_RESEARCH") if data_kind=="PROSPECTIVE_RESEARCH" else "HISTORICAL_OR_SYNTHETIC_RESEARCH",
                "packet_age_seconds":packet_age,
                "rank":c.get("comparison_rank_within_horizon"),
                "side":c.get("side"),"strike":c.get("strike"),"expires_at":c.get("expires_at"),
                "bid":q.get("bid"),"ask":q.get("ask"),"quote_at":q.get("quote_at"),
                "bid_size":q.get("bid_size"),"ask_size":q.get("ask_size"),
                "spread_pct":quote_gate.get("spread_pct"),"quote_age_seconds":quote_gate.get("quote_age_seconds"),
                "quote_source":q.get("source_id"),"quote_metadata_status":quote_gate.get("status"),
                "quote_metadata_valid":quote_gate.get("metadata_valid",False),
                "quote_authenticated":False,"quote_integrity":quote_gate,
                "premium_dollars":c.get("premium_dollars"),"modeled_net_ev":c.get("modeled_net_ev"),
                "joint_stress_ev":c.get("joint_stress_ev"),"execution_stress_ev":c.get("execution_stress_ev"),
                "full_risk_dollars":c.get("full_premium_and_fees_at_risk"),
                "positive_scenario_weight":c.get("positive_scenario_weight"),
                "probability_calibrated":c.get("probability_calibrated",False),
                "scenario_count":c.get("scenario_count"),"matched_days":c.get("matched_days"),
                "rejection_reasons":c.get("rejection_reasons",[]),"decision":"PASS",
                "client_recommendation_authorized":False
            })
    candidates.sort(key=lambda x:(x["horizon"],-(x["joint_stress_ev"] or float("-inf")),x["contract_id"] or ""))
    watchlist=[]
    for row in tape.get("theses",[]):
        if row.get("screen") in ("BULLISH_WATCH","BEARISH_WATCH"):
            watchlist.append({k:row.get(k) for k in ("ticker","screen","benchmark","relative_daily_pp","chart_structure","contradictions","missing","decision")})
    return {
        "status":("CANONICAL_RESEARCH_CANDIDATES" if packet_fresh else "CACHED_STALE_RESEARCH_CANDIDATES") if candidates else "NO_CANONICAL_CANDIDATES",
        "asof":research.get("decision_packet",{}).get("result",{}).get("decision_at"),
        "data_kind":data_kind or None,"candidates":candidates,
        "watchlist":watchlist,
        "raw_contract_observations":contracts.get("rows",[]),
        "counts":{"candidates":len(candidates),"watchlist":len(watchlist),
                  "raw_contract_observations":len(contracts.get("rows",[])),"rejected_or_filtered":rejected},
        "blockers":sorted(set(packet.get("blockers",[])+ameiva_lab.missing_evidence(packet))) if packet else [
            "No current canonical decision dossier is available.",
            "A fresh point-in-time evidence bundle with market, history, catalyst and option-chain inputs is required.",
            "Raw scanner rows and unverified option observations cannot be promoted into contract candidates."
        ],
        "rules":["Candidate is a research shortlist, not a buy recommendation.",
                 "All decisions remain PASS; probability weights are not calibrated.",
                 "Option quotes are not independently authenticated or execution-authorized.",
                 "A watchlist symbol is not an options contract."]
    }
