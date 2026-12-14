import unittest,copy
from datetime import timedelta
from four_model_study import freeze_plan,predict_slot,score_slot,summarize_study
from event_forecast import stamp
from session_clock import EquitySessionClock
from test_event_forecast import fixture

def cohort(signal=True):
    clock=EquitySessionClock(); rows=[]
    for r in fixture(180,signal=signal):
        try:end=clock.end(r["decision_at"],60)
        except ValueError:continue
        r["horizon_basis"]=clock.basis
        r["outcomes"]={"60":dict(r["outcomes"]["60"],horizon_basis=clock.basis,observed_at=end.isoformat(),available_at=(end+timedelta(minutes=1)).isoformat())}
        rows.append(r)
    return rows[:-25],rows[-25:]

def market(q):
    t=(stamp(q["decision_at"])-timedelta(seconds=5)).isoformat()
    return dict(symbol=q["issuer"],decision_at=q["decision_at"],spot=100,rate=.04,dividend_yield=0,source_id="fixture",fingerprint="synthetic",published_at=t,captured_at=t,quote_at=t,quote_verified=True,rights_cleared=True)

class StudyTests(unittest.TestCase):
    def setUp(self):
        self.train,self.test=cohort()
        self.plan=freeze_plan(self.train,self.test,train_cutoff=self.test[0]["decision_at"],data_kind="SYNTHETIC")
    def predict(self,q):return predict_slot(self.plan,self.train,q,market(q),[])
    def score(self,q):
        d=self.predict(q)
        return score_slot(self.plan,d,q,{},observed_by=(stamp(d["target_at"])+timedelta(days=1)).isoformat())
    def test_end_to_end(self):
        r=summarize_study(self.plan,[self.score(q) for q in self.test])
        self.assertEqual(r["opportunities"],25)
        self.assertGreater(r["common_abc"],0)
        self.assertEqual(r["common_all"],0)
        self.assertLess(r["abc_metrics"]["C"]["mae"],r["abc_metrics"]["B"]["mae"])
        self.assertFalse(r["promotion_authorized"])
    def test_overlap(self):
        with self.assertRaises(ValueError):freeze_plan(self.train,self.train,train_cutoff=self.test[0]["decision_at"],data_kind="SYNTHETIC")
    def test_changed_training(self):
        self.train[0]["features"]["reaction"]["value"]+=1
        with self.assertRaises(ValueError):self.predict(self.test[0])
    def test_query_label_ignored(self):
        q=self.test[0]; a=self.predict(q);q["outcomes"]={}
        self.assertEqual(a,self.predict(q))
    def test_changed_label_identity(self):
        q=self.test[0];d=self.predict(q);label=copy.deepcopy(q);label["features"]["reaction"]["value"]+=1
        with self.assertRaises(ValueError):score_slot(self.plan,d,label,{},observed_by=(stamp(d["target_at"])+timedelta(days=1)).isoformat())
    def test_incomplete_cohort(self):
        with self.assertRaises(ValueError):summarize_study(self.plan,[self.score(self.test[0])])
    def test_mutated_decision(self):
        q=self.test[0];d=self.predict(q);d["symbol"]="OTHER"
        with self.assertRaises(ValueError):score_slot(self.plan,d,q,{},observed_by=(stamp(d["target_at"])+timedelta(days=1)).isoformat())
    def test_missing_label(self):
        q=self.test[0];d=self.predict(q);r=score_slot(self.plan,d,None,{},observed_by=(stamp(d["target_at"])+timedelta(days=1)).isoformat())
        self.assertIsNone(r["scores"]["C"]["metrics"])
