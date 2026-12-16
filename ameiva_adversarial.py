"""Deterministic, inspectable adversarial review for Ameiva's local research path.

This is a bounded Python evidence workflow, not an LLM or a claim of human-like reasoning.
"""
def review(question, local_result, dossier):
    symbols = list(local_result.get("symbols", []))
    selected = list(local_result.get("tools", []))
    available = dossier.get("hypothesis_review", [])
    hypotheses = [h for h in available if not symbols or h.get("symbol") in symbols]
    if symbols:
        present = {h.get("symbol") for h in hypotheses}
        for symbol in symbols:
            if symbol not in present:
                hypotheses.append({
                    "symbol": symbol,
                    "observed_screen": None,
                    "bull_case_evidence": ["No current regular-session bullish evidence passed the local gates."],
                    "bear_case_evidence": ["No current regular-session bearish evidence passed the local gates."],
                    "contradictions": [],
                    "uncertainties": ["No symbol-specific market, chart, catalyst or historical evidence was available in the local dossier."],
                    "probabilities": None,
                    "decision": "PASS",
                })
    elif not hypotheses:
        hypotheses = list(available)[:8]
    trace = [
        {"step": "PLAN", "method": "DETERMINISTIC_TOOL_SELECTION",
         "selected_tools": selected, "symbols": symbols},
        {"step": "GATHER", "method": "READ_ONLY_LOCAL_EVIDENCE",
         "source_sections": list(dossier.get("source_inventory", {}).keys()),
         "dossier_sha256": (dossier.get("audit") or {}).get("sha256")},
        {"step": "CHALLENGE", "method": "BULL_BEAR_COUNTERCASE",
         "symbols_reviewed": [h.get("symbol") for h in hypotheses],
         "opposing_case_required": True},
        {"step": "INTEGRITY", "method": "MISSING_AND_CONTRADICTORY_EVIDENCE",
         "blocker_count": len(dossier.get("blockers", [])),
         "blockers": dossier.get("blockers", [])},
        {"step": "DECISION", "decision": "PASS",
         "reason": "No independent quote authentication, calibrated edge and prospective validation gate has been established."},
    ]
    return {
        "method": "DETERMINISTIC_ADVERSARIAL_RESEARCH_R1",
        "model_used": False,
        "symbols": [h.get("symbol") for h in hypotheses],
        "hypotheses": hypotheses,
        "dossier_status": dossier.get("status", "MISSING"),
        "dossier_sha256": (dossier.get("audit") or {}).get("sha256"),
        "next_research_actions": dossier.get("next_research_actions", []),
        "trace": trace,
        "decision": "PASS",
        "probabilities": None,
        "trade_authorized": False,
        "limitations": [
            "The local review applies deterministic evidence rules; it is not hosted-model reasoning.",
            "It cannot retrieve external evidence unless an explicitly configured external research path is enabled.",
            "A missing countercase is not evidence that the opposing thesis is false.",
        ],
    }
