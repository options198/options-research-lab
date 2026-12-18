import csv,json,tempfile,unittest
from datetime import datetime,timezone,timedelta
from pathlib import Path
from unittest.mock import patch
from noesis_workspace import local_market,local_contracts,report,evidence
class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.at=datetime(2026,12,16,16,0,tzinfo=timezone.utc)
    def write(self,name,rows):
        with (self.root/name).open("w",newline="") as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    def bar(self,minutes):
        return dict(Ticker="NVDA",Sector="MAG7",Price="120",**{"Change_%":"1"},Bar_Time_CT=(self.at-timedelta(minutes=minutes)).isoformat(),Status="RECENT_BAR",Signal="BULLISH_WATCH")
    def test_missing_fail_closed(self):
        r=report(self.root,self.at)
        self.assertEqual(r["decision"],"PASS")
        self.assertFalse(r["paper_fills_authorized"])
        self.assertEqual(r["research"]["historical"]["status"],"MISSING_EVIDENCE")
    def test_age_recomputed(self):
        self.write("noesis_latest_scan.csv",[self.bar(1),dict(self.bar(10),Ticker="TSLA")])
        a,b=local_market(self.root,self.at)["rows"]
        self.assertTrue(a["fresh"]);self.assertFalse(b["fresh"])
        self.assertEqual(b["signal"],"PASS_STALE")
    def test_duplicate_symbol_in_one_scanner_is_quarantined(self):
        self.write("noesis_latest_scan.csv",[self.bar(1),self.bar(10)])
        result=local_market(self.root,self.at)
        self.assertEqual(result["rows"],[])
        self.assertEqual(result["diagnostics"]["duplicate_or_empty"],2)
    def test_future_or_unfinished(self):
        self.write("noesis_latest_scan.csv",[self.bar(0),self.bar(-1)])
        self.assertFalse(any(r["fresh"] for r in local_market(self.root,self.at)["rows"]))
    def test_quotes_remain_unverified(self):
        self.write("noesis_contracts_a.csv",[dict(ticker="NVDA",side="P",expiry="2026-12-18",strike=120,bid=3.5,ask=3.6,quote_time=self.at.isoformat())])
        r=local_contracts(self.root)["rows"][0]
        self.assertEqual(r["premium"],360);self.assertAlmostEqual(r["breakeven"],116.4)
        self.assertIn(r["status"],("MISSING_PROVENANCE","INVALID_QUOTE_METADATA"))
        self.assertFalse(r["quote_integrity"]["independently_authenticated"])
        self.assertFalse(r["quote_integrity"]["execution_authorized"])
    def test_crossed_quote_rejected(self):
        self.write("noesis_contracts_a.csv",[dict(ticker="NVDA",side="P",expiry="2026-12-18",strike=120,bid=4,ask=3)])
        rows=local_contracts(self.root)["rows"]
        self.assertEqual(len(rows),1)
        self.assertIn("invalid_bid_ask",rows[0]["quote_integrity"]["invalid_fields"])
        self.assertEqual(rows[0]["status"],"INVALID_QUOTE_METADATA")
    def test_stale_evidence_no_calls(self):
        with patch("noesis_workspace.invoke") as call:
            r=evidence({"query":{"decision_at":(self.at-timedelta(hours=1)).isoformat()}},self.at)
            call.assert_not_called();self.assertEqual(r["bundle"]["status"],"BLOCKED")
    def test_canonical_dispatch(self):
        b={"query":{"decision_at":self.at.isoformat()},"history":[],"variance_panel":[],"market":{},"contracts":[]}
        with patch("noesis_workspace.invoke",return_value={"status":"TEST"}) as call:
            r=evidence(b,self.at)
            self.assertEqual([c.args[0] for c in call.call_args_list],["historical","volatility","contract_ev","contract_ev","contract_ev"])
            self.assertEqual(call.call_args_list[-1].kwargs["max_age"],5)
    def test_canonical_packet_uses_empirical_contract_result(self):
        from noesis_decision_packet import digest
        decision=self.at.isoformat()
        bundle={"data_kind":"PROSPECTIVE_RESEARCH",
                "query":{"issuer":"NVDA","id":"NVDA_EVENT_1","decision_at":decision},
                "history":[],"variance_panel":[],"market":{},"contracts":[]}
        reasoner={"input_sha256":digest(bundle),"symbol":"NVDA","event_id":"NVDA_EVENT_1",
                  "decision_at":decision,"data_kind":"PROSPECTIVE_RESEARCH","questions":{},
                  "evidence":{},"blockers":[],"engines":{"historical_forecast":{}}}
        contract_result={"status":"RESEARCH_ONLY","ranked":[],"rejected":[],"target_at":decision}
        packet={"decision":"PASS","live_authorized":False,"horizons":{"60":{"contracts":[]}}}
        def fake_invoke(name,*args,**kwargs):
            if name=="catalyst_reasoning":return {"status":"RAN_RESEARCH_ONLY","result":reasoner}
            if name=="contract_ev":return {"status":"RAN_RESEARCH_ONLY","result":contract_result}
            return {"status":"RAN_RESEARCH_ONLY","result":{}}
        with patch("noesis_workspace.invoke",side_effect=fake_invoke),patch("noesis_decision_packet.build",return_value=packet) as build:
            result=evidence(bundle,self.at,self.root)
        self.assertEqual(result["decision_packet"]["status"],"RESEARCH_ONLY")
        report_arg=build.call_args.args[0]
        self.assertEqual(report_arg["engines"]["empirical_contract"]["60"]["result"],contract_result)
        self.assertTrue(list((self.root/"noesis_decisions").glob("*.json")))

    def test_cached_packet_remains_visible_but_is_marked_stale(self):
        from noesis_decision_packet import save_packet
        packet={"decision":"PASS","live_authorized":False,"symbol":"NVDA",
                "data_kind":"PROSPECTIVE_RESEARCH","decision_at":(self.at-timedelta(seconds=30)).isoformat(),
                "horizons":{"60":{"contracts":[]}}}
        save_packet(self.root,packet)
        r=report(self.root,self.at)
        self.assertTrue(r["research"]["decision_packet"]["cached"])
        self.assertEqual(r["dossier"]["source_inventory"]["canonical_model"]["status"],"CACHED_STALE_RESEARCH_PACKET")
        self.assertTrue(any("cached or stale" in x for x in r["dossier"]["blockers"]))
        self.assertEqual(r["decision"],"PASS")

    def test_stale_contract_report(self):
        import os
        self.write("noesis_contracts_a.csv",[dict(ticker="NVDA",side="P",expiry="2026-12-18",strike=120,bid=3.5,ask=3.6)])
        p=self.root/"noesis_contracts_a.csv"
        t=(self.at-timedelta(minutes=10)).timestamp()
        os.utime(p,(t,t))
        result=local_contracts(self.root,self.at)
        self.assertEqual(result["status"],"STALE_OR_FUTURE_REPORT")
        self.assertEqual(result["report_age_seconds"],600)
        self.assertFalse(result["quote_timestamp_verified"])
        self.assertFalse(result["execution_authorized"])
    def test_old_decision_blocks_ev(self):
        b={"query":{"decision_at":(self.at-timedelta(seconds=10)).isoformat()},"history":[],"market":{},"contracts":[]}
        with patch("noesis_workspace.invoke",return_value={"status":"TEST"}) as call:
            result=evidence(b,self.at)
            self.assertEqual(result["contract_ev"]["status"],"BLOCKED")
            self.assertNotIn("contract_ev",[c.args[0] for c in call.call_args_list])
    def test_invalid_bundle(self):
        (self.root/"noesis_evidence_bundle.json").write_text("{")
        self.assertFalse(report(self.root,self.at)["live_authorized"])
if __name__=="__main__":unittest.main()
