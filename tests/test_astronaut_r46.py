"""Synthetic timing and attribution checks only."""
from datetime import datetime,timezone,timedelta
from unittest.mock import patch
from tempfile import TemporaryDirectory
from contextlib import closing
import json,os,unittest
from test_astronaut_r38 import fixtures, AT
from test_astronaut_benbsp import response,cache
from test_astronaut_r45 import fixture, AT as EVENT
import astronaut_learning_r46 as learn
import astronaut_quant_r38 as quant
import astronaut_ticker_ai as ai
from astronaut_shadow_r45 import remember

LATER=datetime(2026,12,22,1,tzinfo=timezone.utc)


class Learning(unittest.TestCase):
    def setUp(self):
        d=TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root=d.name

    def model(self,at=AT,n=320):
        date="2026-12-18" if at==AT else "2026-12-21"
        row=fixtures(self.root,"NVDA",captured=at,end=date,n=n)
        model=quant.compute(self.root,row,at)
        quant.track(self.root,model,at)
        return model

    def study(self,at):
        return quant.ledger(self.root,at)["learning"]

    def test_count_days_not_tickers_and_ignore_other_regimes(self):
        votes={"trend":.6,"structure":.4}
        row={"regime":"RISING","votes":votes}
        data=[(str(i),row,.1,"MATURE",None) for i in range(19)]
        data.extend([data[0]]*47)
        data.append(("x",dict(row,regime="FALLING"),.1,"MATURE",None))
        data.append(("y",row,None,"REVISED_BASIS",None))
        self.assertEqual(learn.estimate(votes,"RISING",data)[1],dict(trend=1,structure=1))
        data.append(("z",row,.1,"MATURE",None))
        arms,w,s=learn.estimate(votes,"RISING",data)
        self.assertEqual(s["trend"],20)
        self.assertGreater(w["trend"],w["structure"])
        self.assertGreater(arms["adaptive"],arms["equal"])
        self.assertAlmostEqual(arms["without_structure"],.6)

    def test_never_backdate_or_rewrite(self):
        m=self.model()
        quant.track(self.root,m,AT)
        self.assertEqual(self.study(AT)["frozen"],1)
        self.assertFalse(learn.review(self.root,m,LATER,"UP","test",quant.calendar()))
        self.model(LATER,321)
        self.assertEqual(self.study(AT)["pending"],1)
        r=self.study(LATER)
        self.assertEqual(r["outcomes"],{"MATURE":1})
        self.assertEqual(r["comparisons"]["equal"]["delta"],0.)
        self.assertFalse(r["promotion_authorized"])
        self.assertNotIn("qwen_plus_python_vs_python",r["comparisons"])

    def test_revised_close_excluded(self):
        self.model()
        self.model(LATER,320)
        self.assertEqual(self.study(LATER)["outcomes"],{"REVISED_BASIS":1})
        self.assertFalse(self.study(LATER)["comparisons"])

    def test_event_cutoff(self):
        bundle,engines=fixture()
        remember(self.root,bundle,engines,EVENT)
        self.assertIsNone(learn.catalyst(self.root,"NVDA",EVENT-timedelta(seconds=1)))
        self.assertIsNone(learn.catalyst(self.root,"NVDA",EVENT+timedelta(hours=25)))
        self.model()
        with closing(quant.database(self.root)) as db:
            raw=db.execute("SELECT payload FROM learn_plan").fetchone()[0]
        self.assertEqual(json.loads(raw)["votes"]["reaction_divergence"],.4)

    @patch.dict(os.environ,{"AMEIVA_ENABLE_LOCAL_LLM":"1","AMEIVA_OLLAMA_MODEL":"qwen3:4b-instruct"})
    def test_47_matched_generation_and_future_score(self):
        daily=cache()
        for row in daily["rows"]:
            row.update(fixtures(self.root,row["symbol"]))
        def generate(path,body,timeout):
            raw=response(path,body,timeout)
            msg=json.loads(raw["message"]["content"])
            msg["next_session"]="DOWN"
            raw["message"]["content"]=json.dumps(msg)
            return raw
        with patch.object(quant,"read",return_value=daily),patch.object(ai,"read",return_value=daily):
            quant.cycle(self.root,AT,batch=47,clock=lambda:AT)
            for i in range(47):
                at=AT+timedelta(seconds=i)
                result=ai.cycle(self.root,{},{},"CLOSED",at,generate,lambda:at,require_quant=True)
                self.assertTrue(result["market_inference"],result)
        with closing(quant.database(self.root)) as db:
            self.assertEqual(db.execute("select count(*) from learn_review").fetchone()[0],47)
        self.model(LATER,321)
        self.assertEqual(self.study(LATER)["comparisons"]["qwen_plus_python_vs_python"]["n"],1)
