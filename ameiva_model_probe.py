"""Explicit, bounded hosted-model connectivity smoke test; no private evidence."""
import argparse,json,os
from datetime import datetime,timezone
from ameiva_agent import api

def probe(*, approved=False, transport=api):
    if not approved:
        return {"status":"BLOCKED_APPROVAL","verified":False}
    key=os.environ.get("OPENAI_API_KEY")
    model=os.environ.get("AMEIVA_OPENAI_MODEL")
    if os.environ.get("AMEIVA_ENABLE_LLM")!="1" or not key or not model:
        return {"status":"NOT_CONFIGURED","verified":False}
    payload={"model":model,"store":False,"input":"Call the connectivity_check tool with nonce ameiva-probe-v1.",
             "tools":[{"type":"function","name":"connectivity_check","description":"Return the provided nonce for connectivity testing only.",
                       "parameters":{"type":"object","properties":{"nonce":{"type":"string","enum":["ameiva-probe-v1"]}},
                       "required":["nonce"],"additionalProperties":False},"strict":True}],
             "tool_choice":{"type":"function","name":"connectivity_check"},"max_output_tokens":256}
    try:
        result=transport(payload,key)
        calls=[x for x in result.get("output",[]) if x.get("type")=="function_call"]
        ok=(result.get("status")=="completed" and len(calls)==1 and
            calls[0].get("name")=="connectivity_check" and
            json.loads(calls[0].get("arguments","{}"))=={"nonce":"ameiva-probe-v1"})
        return {"status":"TOOL_CALL_VERIFIED" if ok else "UNEXPECTED_RESPONSE",
                "verified":ok,"checked_at":datetime.now(timezone.utc).isoformat(),
                "scope":"One connectivity/tool-schema test; no market analysis or predictive validation."}
    except Exception as exc:
        return {"status":"FAILED","verified":False,"error_type":type(exc).__name__}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--approve-one-api-request",action="store_true")
    a=p.parse_args()
    result=probe(approved=a.approve_one_api_request)
    print(json.dumps(result,indent=2))
    raise SystemExit(0 if result["verified"] else 1)
