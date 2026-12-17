"""Deterministic mechanics tests. No broker, market API or hosted model."""
from datetime import datetime,timedelta,timezone
from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch

import ameiva_lab as lab
import ameiva_policy as policy
from ameiva_agent import shortlist
from ameiva_assistant import research
from ameiva_opportunities import build
from noesis_decision_packet import digest
from session_clock import EquitySessionClock

AT=datetime(2026,12,16,16,tzinfo=timezone.utc)
CID="XYZ261218C00100000"
CASE=dict(side="C",spot=100,strike=100,target=103,quantity=2,paid=2,iv=40,drop=10,
          hours=48,spread=.06,rate=4)


def fixture():
    ids={"reaction":.01,"relative_strength":.02,"eps_surprise":.1,"guidance_revision":.1}
    start=AT.isoformat()
    bundle={"data_kind":"PROSPECTIVE_RESEARCH","market":{"spot":100},
            "query":{"issuer":"XYZ","decision_at":start,"features":{k:{"value":v} for k,v in ids.items()}}}
    quote=dict(contract_id=CID,underlying="XYZ",expiry="2026-12-18",side="C",strike=100,
               multiplier=100,standard_deliverable=True,quote_verified=True,rights_cleared=True,
               quote_at=start,captured_at=start,source_id="test",fingerprint="test",
               bid=1.94,ask=2,bid_size=5,ask_size=5,spread_cost_dollars=6)
    card=dict(contract_id=CID,quote_metadata_valid=True,quote=quote,side="C",strike=100,
              passes_provisional_model_filters=True,decision="PASS",full_premium_and_fees_at_risk=203.30,
              modeled_net_ev=12,joint_stress_ev=2)
    packet=dict(symbol="XYZ",input_sha256=digest(bundle),decision_at=start,decision="PASS",
                data_kind="PROSPECTIVE_RESEARCH",live_authorized=False,blockers=[],
                questions={k:{"status":"METADATA_ACCEPTED"} for k in ("expectations","outlook","event","priced_in")},
                horizons={"60":{"contracts":[card],"target_at":(AT+timedelta(hours=1)).isoformat(),
                                 "forecast_status":"RESEARCH_DISTRIBUTION"}})
    return bundle,packet


def exit_quote(offset=0):
    t=(AT+timedelta(hours=1,seconds=offset)).isoformat()
    return dict(contract_id=CID,quote_at=t,captured_at=t,bid=2.5,ask=2.55,bid_size=2,ask_size=2,
                feed="opra",source_id="fixture",fingerprint="test")


class LabTest(unittest.TestCase):
    def test_long_call_and_put_expiry(self):
        for side,target,be in [("C",103,102),("P",97,98)]:
            r=lab.manual(dict(CASE,side=side,target=target))
            self.assertEqual(r["expiry_breakeven_before_fees"],be)
            self.assertEqual(r["rows"][-1]["base"]["target_net"],198.7)
            self.assertEqual(r["rows"][-1]["base"],r["rows"][-1]["stress"])
            self.assertFalse(r["live_authorized"])
            self.assertIsNone(r["probability"])
            self.assertAlmostEqual(r["required_exit_bid"],2.033)
            self.assertEqual(r["premium"],400)
            self.assertEqual(r["rows"][-1]["base"]["unchanged_net"],-401.3)

    def test_lower_iv_changes_required_move(self):
        for side,sign in [("C",1),("P",-1)]:
            r=lab.manual(dict(CASE,side=side))["rows"][0]
            self.assertGreater(sign*(r["stress"]["required_spot"]-r["base"]["required_spot"]),0)
            self.assertLess(r["stress"]["target_net"],r["base"]["target_net"])

    def test_input_quality(self):
        for kw in (dict(quantity=True),dict(quantity=2.1),dict(side="Z"),dict(strike=-1),
                   dict(iv=float("nan")),dict(drop=40),dict(hours=0)):
            with self.assertRaises(ValueError):
                lab.manual(dict(CASE,**kw))

    def test_unreachable_break_even(self):
        r=lab.manual(dict(CASE,side="P",strike=1,paid=.9999,spread=.25))
        self.assertIsNone(r["rows"][0]["base"]["required_spot"])
        self.assertIsNone(r["last_positive_sample_hours"])

    def test_history_or_simulation_cannot_be_current(self):
        for kind in ("SYNTHETIC","HISTORICAL_RECONSTRUCTION","UNKNOWN"):
            b,p=fixture()
            p["data_kind"]=kind
            w={"result":p}
            state={"research":{"decision_packet":w},"asof":AT.isoformat()}
            self.assertNotIn("CURRENT", lab.packet_label(w,AT))
            self.assertEqual(shortlist(state,[])["candidates"],[])
            self.assertEqual(build({}, {}, {}, state["research"],AT)["candidates"],[])
            answer=research("XYZ contracts forecast",state)
            self.assertNotIn("CURRENT_PROSPECTIVE",answer["answer"])
            self.assertEqual(answer["decision"],"PASS")

    def test_no_unjustified_shortlist(self):
        b,p=fixture()
        w={"result":p}
        self.assertEqual(lab.packet_label(w,AT+timedelta(seconds=6)),"CACHED_STALE_RESEARCH")
        self.assertEqual(lab.packet_label(w,AT-timedelta(seconds=1)),"FUTURE_PACKET")
        self.assertEqual(lab.packet_label(dict(w,cached=True),AT),"CACHED_STALE_RESEARCH")
        del p["questions"]["expectations"]
        self.assertIn("catalyst:expectations",lab.missing_evidence(p))
        self.assertEqual(build({}, {}, {}, {"decision_packet":w},AT)["candidates"],[])
        self.assertEqual(shortlist({"research":{"decision_packet":w},"asof":AT.isoformat()},[])["candidates"],[])

    def test_price_margin(self):
        b,p=fixture()
        c=lab.economics(p)["horizons"]["60"]["contracts"][0]
        self.assertAlmostEqual(c["stress_zero_ev_premium"],2.02)
        self.assertAlmostEqual(c["zero_ev_premium"],2.12)
        c["joint_stress_ev"]=-4
        self.assertEqual(lab.economics(p)["horizons"]["60"]["contracts"][0]["assessment"],"FAILS_STRESS")

    def test_variance_uses_preopen_availability(self):
        from volatility_intelligence import BASIS
        row=dict(symbol="XYZ",source_id="test",session="2026-12-15",available_at="2026-12-15T21:00:01Z",
                 basis=BASIS,complete=True,verified=True,rights_cleared=True,rv=.0001,close_return=.01,fingerprint="x")
        clock=EquitySessionClock()
        ans=lab.dated_variance([row],AT,clock=clock,symbol="XYZ")
        self.assertEqual(ans["target_session"],"2026-12-16")
        self.assertEqual(ans["reason"],"warmup")
        self.assertFalse(ans["frozen_before_open"])
        for invalid in (dict(row,available_at="2026-12-16T15:59:00Z"),dict(row,symbol="OTHER"),
                        dict(row,available_at="2026-12-17T12:00:00Z"),dict(row,session="2026-12-14",available_at="2026-12-14T22:00:00Z")):
            with self.assertRaises(ValueError):
                lab.dated_variance([invalid],AT,clock=clock,symbol="XYZ")

    def test_thesis_requires_subsequent_bar(self):
        _,p=fixture()
        p["opening_high"]=100
        chart=dict(signal_eligible=True,last_completed_at=AT.isoformat(),spot=99,vwap_est=100,momentum_15m_pct=-1)
        tape={"charts":{"XYZ":chart},"theses":[{"ticker":"XYZ","relative_daily_pp":-1}]}
        later=AT+timedelta(minutes=5)
        self.assertEqual(lab.review_thesis(p,tape,later)[0]["status"],"NO_FRESH_CONFIRMATION")
        chart["last_completed_at"]=later.isoformat()
        r=lab.review_thesis(p,tape,later)[0]
        self.assertEqual(r["status"],"THESIS_WEAKENED")
        self.assertEqual(len(r["reasons"]),4)
        self.assertEqual(lab.review_thesis(p,tape,AT+timedelta(hours=1))[0]["status"],"HORIZON_ENDED")

    def test_past_report_excludes_later_unknown_and_wrong_side(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"noesis_contracts_20261216_100000.csv"
            f.write_text("ticker,side,strike,expiry,retrieved_at,bid,ask\n"+
                         "".join("XYZ,C,100,2026-12-18,"+dt+",1,2\n" for dt in
                                 ["2026-12-16T09:00:00-06:00",AT.isoformat(),"unknown"])+
                         "XYZ,P,100,2026-12-18,2026-12-16T09:00:00-06:00,1,2\n")
            data=dict(symbol="XYZ",strike=100,side="C",expiry="2026-12-18",before=AT.isoformat())
            r=lab.trace(d,data)
            self.assertEqual((r["matches"],r["later"],r["unknown"]),(1,1,1))
            self.assertEqual(r["rows"][0]["quote_time"],"UNVERIFIED")
            with self.assertRaises(ValueError):
                lab.trace(d,dict(data,before="2026-12-16T09:01:00"))


class PolicyTest(unittest.TestCase):
    def test_compare_and_freeze(self):
        b,p=fixture()
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(policy.register(d,p,b,AT),1)
            self.assertEqual(policy.register(d,p,b,AT),0)
            self.assertEqual(policy.report(d,AT)["pending"],1)
            at=AT+timedelta(hours=2)
            self.assertEqual(policy.report(d,at)["unresolved"],1)
            f=Path(d)/"ameiva_validation_observations.json"
            f.write_text(json.dumps([exit_quote()]))
            r=policy.report(d,at)
            rows={x["rule"]:x for x in r["rows"]}
            self.assertEqual(rows["trend"]["mean_net"],44.7)
            self.assertEqual(rows["trend"]["mean_stress"],28.7)
            self.assertEqual(rows["adaptive"]["mean_net"],0)
            self.assertEqual(rows["cash"]["mean_net"],0)
            self.assertFalse(r["actual_fills"])
            f.write_text(json.dumps([dict(exit_quote(),bid=.01)]))
            self.assertEqual(policy.report(d,at)["rows"],r["rows"])

    def test_synthetic_stale_incomplete_or_revised_never_enters(self):
        with tempfile.TemporaryDirectory() as d:
            for change in (dict(data_kind="SYNTHETIC"),dict(live_authorized=True),
                           dict(blockers=["catalyst:outlook"]),dict(questions={}),dict(input_sha256="bad")):
                b,p=fixture()
                with self.assertRaises(ValueError):
                    policy.register(d,dict(p,**change),b,AT)
            b,p=fixture()
            with self.assertRaises(ValueError):
                policy.register(d,p,b,AT+timedelta(seconds=6))
            policy.register(d,p,b,AT)
            b["revision"]=1
            with self.assertRaises(ValueError):
                policy.register(d,dict(p,input_sha256=digest(b)),b,AT)

    def test_missing_ambiguous_or_early_exit(self):
        b,p=fixture()
        case=dict(target=p["horizons"]["60"]["target_at"],choices=policy.choices(p,b,"60"))
        case["choices"]["adaptive"]=None
        for batch in ([exit_quote(-1)],[exit_quote(6)],[dict(exit_quote(),feed="indicative")],
                      [exit_quote(),dict(exit_quote(),bid=2.2)],[dict(exit_quote(),bid=0)]):
            self.assertEqual(policy.mark(case,{CID:batch},AT+timedelta(hours=2))["status"],"UNRESOLVED")

    def test_no_future_or_single_winner_learning(self):
        cases={}
        outcomes={}
        for i in range(20):
            t=AT-timedelta(days=i+3)
            cases[i]=dict(decision=t.isoformat(),target=(t+timedelta(hours=1)).isoformat(),horizon="60",
                          choices={k:(True if k=="trend" else None) for k in policy.RULES})
            outcomes[i]=dict(status="COMPLETE",scored_at=(t+timedelta(hours=2)).isoformat(),
                             stress={k:(10 if k=="trend" else 0) for k in policy.RULES})
        self.assertEqual(policy.learn(cases,outcomes,"60",AT)[0],"trend")
        self.assertEqual(policy.learn(cases,outcomes,"390",AT)[0],"cash")
        outcomes[1]["scored_at"]=AT.isoformat()
        self.assertEqual(policy.learn(cases,outcomes,"60",AT)[0],"cash")
        outcomes[1]["scored_at"]=(AT-timedelta(days=1)).isoformat()
        for i in range(1,20):
            outcomes[i]["stress"]["trend"]=-.01
        self.assertEqual(policy.learn(cases,outcomes,"60",AT)[0],"cash")

    def test_completed_bar_and_volume_rules(self):
        b,p=fixture()
        with patch("ameiva_policy.chart_at",return_value={"structure":"ABOVE_RANGE_AND_VWAP",
                       "momentum_5m_pct":1,"momentum_15m_pct":1,"recent_volume_ratio":1.4}):
            r=policy.choices(p,b,"60")
            self.assertEqual(r["participation"]["id"],CID)
            self.assertEqual(r["breakout"]["id"],CID)
        b["chart_snapshot"]={"symbol":"XYZ","source_id":"test","fingerprint":"test","rights_cleared":True,
                             "bars":[{"end_at":AT.isoformat()}],"captured_at":(AT+timedelta(seconds=1)).isoformat()}
        with self.assertRaises(ValueError):
            policy.chart_at(b)

    def test_journal_detects_modified_bytes(self):
        b,p=fixture()
        with tempfile.TemporaryDirectory() as d:
            policy.register(d,p,b,AT)
            db=policy.connect(d)
            with db:
                db.execute("UPDATE journal SET record=?", (b"{}",))
            db.close()
            with self.assertRaises(ValueError):
                policy.report(d,AT)
