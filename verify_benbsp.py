"""Opt-in local Qwen smoke test. No trading, production receipts or data downloads."""
import json
from ameiva_ollama_r26 import _LOCK, configured, model, chat, request
from astronaut_quant_r38 import read_models
from astronaut_research_cache import SYMBOLS, now
from astronaut_recovery_r39 import digest
from astronaut_benbsp import READY


def check(root, transport=request):
    if not configured() or not model().lower().startswith("qwen"):
        raise RuntimeError("Enable local Qwen before verification")
    if not _LOCK.acquire(blocking=False):
        raise RuntimeError("Local inference busy")
    try:
        rows = read_models(root,now())["rows"]
        inputs = {}
        for symbol in SYMBOLS:
            b = rows.get(symbol,{}).get("benbsp",{})
            if b.get("status")==READY:
                inputs[symbol] = [b["setup"],b["regime"],b["benchmark_confirms"],
                                  b["momentum_fading"],b["matched_paths"]]
        if set(inputs)!=set(SYMBOLS):
            raise ValueError("Missing current structure: "+str(sorted(set(SYMBOLS)-set(inputs))))
        proof = {}
        def capture(path, body, timeout):
            raw = transport(path,body,timeout)
            if (raw.get("model") not in (model(),model()+":latest") or
                    type(raw.get("eval_count")) is not int or raw["eval_count"]<=0):
                raise ValueError("invalid local generation")
            proof["tokens"]=raw["eval_count"]
            return raw
        # Isolate each ticker. Cross-symbol copying is easy to miss in one long JSON object.
        result = {}
        tokens = 0
        for symbol, values in inputs.items():
            setup,regime,confirmed,fading,n = values
            choices = ["unverified_data","uncalibrated"]
            if rows[symbol]["benbsp"]["trend_conflict"]:
                choices.append("trend_conflict")
            if confirmed is False:
                choices.append("weak_benchmark")
            if fading:
                choices.append("fading")
            if n<10 and rows[symbol]["benbsp"]["direction"]:
                choices.append("few_examples")
            if setup=="NO_SETUP":
                choices.append("no_setup")
            schema = dict(type="object",required=["limitation"],additionalProperties=False,
                          properties={"limitation":dict(type="string",enum=choices)})
            answer = chat("Identify the most relevant research limitation for this stock. "
                          "Data order: symbol, setup, trend, benchmark confirms, fading, matched count. "
                          "Use only supplied evidence.",[symbol,*values],schema,capture,
                          max_tokens=64,timeout=120,num_ctx=2048)
            if set(answer)!={"limitation"} or answer["limitation"] not in choices:
                raise ValueError("invalid assessment for "+symbol)
            result[symbol]=answer["limitation"]
            tokens+=proof["tokens"]
        return dict(model=model(),input_hash=digest(inputs),count=len(result),limitations=result,
                    decision="PASS",execution_authorized=False,full_ticker_reviews=False,tokens=tokens)
    finally:
        _LOCK.release()


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",help="Parent directory of AstronautData")
    result=check(parser.parse_args().root)
    print(json.dumps(result,indent=2))
