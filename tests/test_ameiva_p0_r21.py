import csv,json,hashlib,os,tempfile,unittest
from datetime import datetime,timezone,timedelta
from pathlib import Path
from unittest.mock import patch,Mock
from ameiva_contract_discovery_r21 import discover
from ameiva_evidence_inbox_r21 import prepare
from ameiva_source_worker import cycle
from ameiva_snapshot_adapter import normalize
from noesis_workspace import local_contracts,read_evidence_bundle
from event_forecast import FEATURES

AT=datetime(2026,12,16,15,0,tzinfo=timezone.utc)

class P0Tests(unittest.TestCase):
    def test_multiple_issuer_reports(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            for s in ("NVDA","CRWV"):
                (p/f"ameiva_contracts_{s}_20261216T150000_000000Z.csv").write_text(
                    "ticker,contract_id,side,expiry,strike,bid,ask\n"+f"{s},{s}261218C00120000,C,2026-12-18,120,2,2.1\n")
            r=local_contracts(p,AT)
            self.assertEqual({x["ticker"] for x in r["rows"]},{"NVDA","CRWV"})
            self.assertFalse(r["execution_authorized"])
            self.assertEqual(r["quote_metadata_valid_count"],0)
            (p/"ameiva_contracts_NVDA_20261216T150000_000000Z.csv").write_text(
                "ticker,contract_id,side,expiry,strike,bid,ask\nCRWV,CRWV261218C00120000,C,2026-12-18,120,2,2.1\n")
            r=local_contracts(p,AT)
            self.assertEqual(r["issuer_mismatch_reports"],["NVDA"])
            self.assertEqual(len(r["rows"]),1)
    def test_collection_approval_and_multiple_symbols(self):
        config={"AMEIVA_OPRA_SYMBOLS":"CRWV,NVDA","AMEIVA_OPRA_COLLECTION_APPROVED":"1",
                "APCA_API_KEY_ID":"fixture","APCA_API_SECRET_KEY":"fixture"}
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,config,clear=True):
            capture=Mock()
            status=cycle(d,sec_capture=Mock(),chain_capture=capture,export_snapshot=Mock(return_value={"rows":3}),regular_session=True)
            self.assertEqual(capture.call_count,2)
            self.assertEqual(set(status),{"OPRA:CRWV","OPRA:NVDA"})
            self.assertEqual(status["OPRA:CRWV"]["status"],"CAPTURED_UNVERIFIED")
    def test_real_identity_discovery_no_synthetic_contracts(self):
        market={"rows":[dict(ticker="CRWV",price=51,fresh=True,session_class="REGULAR",bar_end_at=AT.isoformat())]}
        rows=[]
        for side in ("C","P"):
            for strike in (50,51,52,80):
                rows.append(dict(ticker="CRWV",contract_id=f"CRWV261218{side}{strike*1000:08}",side=side,expiry="2026-12-18",
                    strike=strike,captured_at=AT.isoformat(),quote_source="alpaca_opra_requested"))
        self.assertEqual(len(discover(market,{"rows":rows},AT,["CRWV"])),6)
        self.assertEqual(discover(market,{"rows":[rows[0],rows[0]]},AT,["CRWV"]),[])
        market["rows"][0]["fresh"]=False
        self.assertEqual(discover(market,{"rows":rows},AT,["CRWV"]),[])
    def test_duplicate_across_snapshot_pages(self):
        c="CRWV261218C00051000"
        q={"latestQuote":{"t":AT.isoformat(),"bp":2,"ap":2.1,"bs":1,"as":1}}
        page={"received_at":AT.isoformat(),"payload":{"snapshots":{c:q}}}
        r,rejected=normalize({"source":"alpaca_opra_requested","pages":[dict(page,payload=dict(page["payload"],next_page_token="x")),page]})
        self.assertEqual(r,[])
        self.assertEqual(len(rejected),1)
    def test_strict_direct_json(self):
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{},clear=True):
            p=Path(d)/"ameiva_evidence_bundle.json"
            for raw in ('{"query":{},"query":{}}','{"query":{"v":1e999}}','{"query":{"v":NaN}}'):
                p.write_text(raw)
                self.assertIsNone(read_evidence_bundle(d)[0])
    def test_producer_manifest_and_fail_closed_on_replacement(self):
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{},clear=True):
            p=Path(d)/"ameiva_evidence_inbox";p.mkdir()
            before=(AT-timedelta(minutes=30)).isoformat();pub=(AT-timedelta(minutes=15)).isoformat()
            f={"source_id":"fixture","fingerprint":"fixture","asof":before,"available_at":before,"value":.1}
            item={"source_id":"fixture","fingerprint":"fixture","summary":"Synthetic regression input",
                  "public":True,"rights_cleared":True,"asof":before,"available_at":before}
            components={"query":{"id":"fixture","issuer":"CRWV","kind":"earnings","source_id":"fixture","fingerprint":"fixture",
                "public":True,"rights_cleared":True,"published_at":pub,"captured_at":pub,"decision_at":AT.isoformat(),
                "horizon_basis":"XNYS_REGULAR_TRADING_MINUTES_V1","features":{k:dict(f) for k in FEATURES}},
                "catalyst":{k:dict(item) for k in ("event","expectations","outlook","priced_in")},
                "evidence":{},"history":[],"market":{"symbol":"CRWV"},"contracts":[]}
            refs={}
            for k,v in components.items():
                raw=json.dumps(v).encode();(p/(k+".json")).write_bytes(raw);refs[k]=hashlib.sha256(raw).hexdigest()
            marker={"schema":"AMEIVA_COMPONENT_PRODUCER_R21","data_kind":"PROSPECTIVE_RESEARCH","components":refs}
            (p/"producer.json").write_text(json.dumps(marker))
            b,status=read_evidence_bundle(d)
            self.assertEqual(b["query"]["issuer"],"CRWV")
            self.assertFalse(b["assembly"]["independent_authentication"])
            self.assertEqual(prepare(p)["status"],"UNCHANGED_ASSEMBLED_UNVERIFIED")
            (p/"history.json").write_text("[1]")
            self.assertIsNone(read_evidence_bundle(d)[0])
            self.assertEqual(read_evidence_bundle(d)[1]["status"],"PRODUCER_OR_COMPONENT_REJECTED")
    def test_discovered_universe_is_bounded_and_rejects_conflicts(self):
        from ameiva_managed_scanner import discover_universe,UNIVERSE
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"noesis_latest_scan.csv"
            p.write_text("Ticker,Sector\nALAB,AI_INFRA\nCRDO,AI_INFRA\nTEST,TECH\nTEST,SEMIS\nBTC-USD,AI_INFRA\n")
            r=discover_universe(d)
            self.assertEqual(r["ALAB"],"AI_INFRA")
            self.assertEqual(r["CRDO"],"AI_INFRA")
            self.assertNotIn("TEST",r)
            self.assertNotIn("BTC-USD",r)
            self.assertTrue(set(UNIVERSE)<=set(r))
    def test_history_inventory_quarantines_conflicting_endpoints(self):
        from ameiva_history_audit_r21 import audit
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"noesis_market_history.csv"
            p.write_text("Ticker,Bar_Time_CT,Price\nCRWV,2026-12-16T14:30:00Z,50\nCRWV,2026-12-16T14:30:00Z,50\nCRWV,2026-12-16T14:45:00Z,51\nCRWV,2026-12-16T14:45:00Z,52\nNVDA,2026-12-16T14:30:00Z,120\nNVDA,2026-12-16T14:45:00Z,121\n")
            r=audit(p,AT)
            self.assertEqual(r["counts"]["rows"],6)
            self.assertEqual(r["conflicting_keys"],1)
            self.assertEqual(r["usable_price_keys"],3)
            self.assertEqual(r["exact_endpoint_pairs"]["15"],1)
            self.assertFalse(r["training_authorized"])
    def test_dependency_profile_changes_for_stream(self):
        from setup_ameiva import profile
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/"requirements.txt").write_text("numpy==2.3.5")
            (p/"requirements-stream.txt").write_text("websockets>=15,<16")
            self.assertNotEqual(profile(p,{})[1],profile(p,{"AMEIVA_ENABLE_OPTION_STREAM":"1"})[1])
if __name__=="__main__":unittest.main()
