"""Normalize captured Alpaca option snapshots into Ameiva's observation CSV.

Offline only: no vendor calls, no fabricated quote times, no entitlement or
deliverable attestations. A content hash is not independent authentication.
"""
import argparse
import csv
import hashlib
import json
import os
import re
import tempfile
from datetime import date, datetime
from pathlib import Path

FIELDS = ("contract_id", "ticker", "side", "expiry", "strike", "bid", "ask",
          "bid_size", "ask_size", "quote_at", "captured_at", "source_id",
          "fingerprint", "multiplier", "quote_verified", "rights_cleared",
          "standard_deliverable")

def identity(symbol):
    match = re.fullmatch(r"([A-Z0-9. ]{1,6})(\d{6})([CP])(\d{8})", symbol)
    if not match:
        raise ValueError("unsupported contract identity")
    root, expiry, side, strike = match.groups()
    expiration = date(2000 + int(expiry[:2]), int(expiry[2:4]), int(expiry[4:]))
    return root.strip(), expiration.isoformat(), side, int(strike) / 1000

def aware(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return value if parsed.utcoffset() is not None else None
    except ValueError:
        return None

def normalize(capture):
    if capture.get("source") != "alpaca_opra_requested":
        raise ValueError("unsupported capture source")
    pages = capture.get("pages")
    if not isinstance(pages, list) or not pages:
        raise ValueError("missing capture pages")
    rows, rejected, seen, duplicate = [], [], set(), set()
    for index, page in enumerate(pages):
        payload = page.get("payload") if isinstance(page, dict) else None
        snapshots = payload.get("snapshots") if isinstance(payload, dict) else None
        if not isinstance(snapshots, dict):
            raise ValueError("invalid snapshot page")
        if index == len(pages)-1 and payload.get("next_page_token"):
            raise ValueError("incomplete pagination")
        for contract, snapshot in sorted(snapshots.items()):
            try:
                ticker, expiry, side, strike = identity(contract)
                if contract in seen:
                    duplicate.add(contract)
                    raise ValueError("duplicate contract")
                seen.add(contract)
                quote = snapshot.get("latestQuote") if isinstance(snapshot, dict) else None
                if not isinstance(quote, dict):
                    raise ValueError("missing latestQuote")
                received = aware(page.get("received_at"))
                raw = {"contract": contract, "quote": quote, "received_at": received,
                       "requested_at": page.get("requested_at"), "url": page.get("url")}
                digest = hashlib.sha256(json.dumps(raw, sort_keys=True,
                    separators=(",", ":"), allow_nan=False).encode()).hexdigest()
                rows.append(dict(contract_id=contract, ticker=ticker, side=side,
                    expiry=expiry, strike=strike, bid=quote.get("bp"), ask=quote.get("ap"),
                    bid_size=quote.get("bs"), ask_size=quote.get("as"),
                    quote_at=aware(quote.get("t")), captured_at=received,
                    source_id="alpaca_opra_requested", fingerprint="sha256:"+digest,
                    multiplier=None, quote_verified=False, rights_cleared=False,
                    standard_deliverable=False))
            except (ValueError, TypeError, OverflowError) as exc:
                rejected.append({"contract": contract, "reason": str(exc)})
    return [r for r in rows if r["contract_id"] not in duplicate], rejected

def export(capture_path, output_path):
    output = Path(output_path)
    if not output.name.startswith("ameiva_contracts_") or output.suffix != ".csv":
        raise ValueError("output must be ameiva_contracts_*.csv")
    rows, rejected = normalize(json.loads(Path(capture_path).read_text(encoding="utf-8-sig")))
    if not rows:
        raise ValueError("no observations; existing CSV left untouched")
    output.parent.mkdir(parents=True, exist_ok=True)
    # Publish a complete new snapshot; never overwrite an existing observation file.
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="",
                dir=output.parent, delete=False) as handle:
            tmp = Path(handle.name)
            writer = csv.DictWriter(handle, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(rows)
        os.link(tmp, output)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
    return {"rows": len(rows), "rejected": rejected, "output": str(output),
            "independent_authentication": False, "decision": "PASS"}

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture")
    parser.add_argument("output")
    args = parser.parse_args()
    print(json.dumps(export(args.capture, args.output), indent=2))
