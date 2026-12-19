"""Synthetic fixtures only, no network, fills or profitability claims."""
import json
import os
import tempfile
import unittest
from datetime import datetime,timezone,timedelta
from pathlib import Path
from unittest.mock import patch
from contextlib import closing
from noesis_stream import Ledger
from astronaut_shadow_r45 import remember,latest,reconcile,database,hypothesis
from astronaut_ticker_ai import cycle,review_state
from test_astronaut_r36 import cache,market,transport
from event_forecast import FEATURES
from astronaut_recovery_r39 import digest

AT=datetime(2026,12,18,17,tzinfo=timezone.utc)
CID="NVDA261224C00150000"

def fixture():
    fields={k:dict(value=-.01 if k=="reaction" else .1,source_id="test",fingerprint="fixture",
                    asof=AT.isoformat(),available_at=AT.isoformat()) for k in FEATURES}
    query=dict(id="fixture",issuer="NVDA",kind="earnings",features=fields,rights_cleared=True,
               public=True,source_id="test",fingerprint="fixture",decision_at=AT.isoformat(),
               published_at=AT.isoformat(),captured_at=AT.isoformat())
    bundle=dict(query=query,data_kind="PROSPECTIVE_RESEARCH")
    before=(AT-timedelta(hours=1)).isoformat()
    bundle["catalyst"]={"expectations":dict(public=True,rights_cleared=True,source_id="test",fingerprint="fixture",
                                             asof=before,available_at=before)}
    quote=dict(contract_id=CID,underlying="NVDA",expiry="2026-12-24T21:00:00+00:00",
               side="C",strike=150,multiplier=100,standard_deliverable=True,rights_cleared=True,
               quote_verified=True,source_id="test",fingerprint="fixture",ask=2,bid=1.98,
               bid_size=2,ask_size=2,quote_at=AT.isoformat(),captured_at=AT.isoformat())
    card=dict(quote=quote,contract_id=CID,modeled_net_ev=5,passes_cross_model_review=True)
    slot=dict(status="MODELED_RESEARCH_ONLY",target_at=(AT+timedelta(hours=1)).isoformat(),contracts=[card])
    packet=dict(input_sha256=digest(bundle),symbol="NVDA",decision_at=AT.isoformat(),event_id="fixture",decision="PASS",
                data_kind=bundle["data_kind"],horizons={"60":slot})
    return bundle,dict(decision_packet=dict(result=packet))


class Shadow(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root=Path(d.name)
        self.bundle,self.engines=fixture()
        self.ledger=Ledger(str(self.root/"ameiva_supervised_stream.sqlite3"),legacy_signals=False)
        self.addCleanup(self.ledger.db.close)
        self.ledger.health("opra","subscribed",AT)

    def push(self,seconds,bid,feed="opra",cid=CID):
        at=AT+timedelta(seconds=seconds)
        self.ledger.record(feed,dict(S=cid,T="q",bp=bid,ap=bid+.02,bs=2,t=at.isoformat(),**{"as":2}),at)

    def register(self):
        return remember(self.root,self.bundle,self.engines,AT)

    def test_full_cost_replay(self):
        self.assertEqual(self.register(),"RECORDED")
        self.assertEqual(self.register(),"DUPLICATE")
        self.assertEqual(reconcile(self.root,AT)["pending"],1)
        self.push(0,1)
        self.push(2,1.98)
        self.push(3599,9)
        self.push(3602,2.10)
        self.push(3603,6)
        t=AT+timedelta(hours=2)
        out=reconcile(self.root,t)
        self.assertEqual(out["cases"],1)
        self.assertAlmostEqual(out["resolved_only_mean"],4.7)
        self.assertAlmostEqual(out["double_cost_mean"],-.6)
        self.assertFalse(out["profitability_verified"])
        self.assertEqual(out,reconcile(self.root,t))
        with closing(database(self.root)) as db:
            self.assertEqual(db.execute("select count(*) from outcomes").fetchone()[0],1)

    def test_audit_replays_and_detects_altered_costs(self):
        from astronaut_shadow_r45 import replay,run
        self.register()
        self.push(2,1.98)
        self.push(3602,2.20)
        result=run(self.root,AT+timedelta(hours=2))
        self.assertEqual(result["stream_health"]["status"],"subscribed")
        self.assertEqual(replay(self.root)["status"],"REPLAY_MATCH")
        with closing(database(self.root)) as db, db:
            db.execute("UPDATE outcomes SET payload='{}'")
        self.assertEqual(replay(self.root)["status"],"MISMATCH")

    def test_exclusions(self):
        self.register()
        self.push(2,1.98)
        self.push(3601,5,"indicative")
        self.push(3602,6,cid="NVDA261224P00150000")
        self.ledger.health("opra","stopped",AT+timedelta(seconds=3602))
        self.push(3603,7)
        self.push(3610,8)
        out=reconcile(self.root,AT+timedelta(hours=2))
        self.assertEqual(out["outcomes"],{"MISSING_EXIT":1})
        self.assertIsNone(out["resolved_only_mean"])

    def test_invalid_event(self):
        with self.assertRaises(ValueError):
            remember(self.root,self.bundle,self.engines,AT+timedelta(seconds=6))
        self.bundle["query"]["public"]=False
        with self.assertRaises(ValueError):
            self.register()
        self.assertEqual(latest(self.root,AT),{})

    @patch.dict(os.environ,{"AMEIVA_ENABLE_LOCAL_LLM":"1","AMEIVA_OLLAMA_MODEL":"qwen3:4b"})
    def test_event_reorders_and_expires(self):
        self.register()
        self.assertEqual(latest(self.root,AT)["NVDA"]["expectation_reaction"],"DIVERGENCE")
        with patch("astronaut_ticker_ai.read",return_value=cache()):
            r=cycle(self.root,market(AT),{},"REGULAR",AT,transport,lambda:AT)
            self.assertTrue(r["market_inference"],r)
            self.assertEqual(r["symbol"],"NVDA")
            self.assertIn("event_NVDA",review_state(self.root,AT,cache())["reviews"]["NVDA"]["sources"])
        self.assertFalse(latest(self.root,AT+timedelta(minutes=31)))

    def test_late_expectation_blocks_case(self):
        self.bundle["catalyst"]["expectations"]["available_at"]=AT.isoformat()
        self.engines["decision_packet"]["result"]["input_sha256"]=digest(self.bundle)
        self.assertEqual(self.register(),"MEMORY_ONLY")
        self.assertEqual(reconcile(self.root,AT)["cases"],0)

    def test_listing_does_not_imply_quote(self):
        from astronaut_shadow_r45 import chain_coverage
        from astronaut_feeds_r34 import catalog
        catalog(self.root,"NVDA",[dict(code="US.NVDA261224C150000")],AT)
        report=chain_coverage(self.root,AT)
        self.assertEqual(report["missing"],1)
        self.assertFalse(report["complete_chain"])
