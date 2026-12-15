import unittest,json
from point_in_time_sources import capture_sec,sec_events,capture_fred,fred_observations,quote_record

class Response:
    def __init__(self,p):self.p=p
    def __enter__(self):return self
    def __exit__(self,*a):pass
    def read(self,n):return json.dumps(self.p).encode()
def opener(p):return lambda *a,**k:Response(p)

class SourceTests(unittest.TestCase):
    def sec(self):
        p={"cik":"723125","filings":{"files":[],"recent":{"accessionNumber":["0000723125-24-000001","0000723125-24-000002"],"acceptanceDateTime":["2024-01-02T20:00:00Z","2024-01-03T20:00:00Z"],"filingDate":["2024-01-02","2024-01-03"],"form":["8-K","10-Q"],"primaryDocument":["a.htm","b.htm"]}}}
        return capture_sec("723125",agent="Research contact@example.com",opener=opener(p))
    def fred(self):
        p={"count":2,"offset":0,"observations":[{"date":"2023-12-01","realtime_start":"2024-01-02","realtime_end":"2024-01-02","value":"3.2"},{"date":"2023-12-02","realtime_start":"2024-01-02","realtime_end":"2024-01-02","value":"."}]}
        return capture_fred("TEST","2024-01-02","2023-12-01","2023-12-31",api_key="fake-secret",opener=opener(p))
    def quote(self):
        return dict(source_id="fixture",contract_id="test",symbol="SPY",contract_definition_id="d",rights_record_id="r",quote_at="2024-01-03T15:00:20Z",interval_end="2024-01-03T15:01:00Z",available_at="2024-01-03T15:01:01Z",expires_at="2024-01-19T21:00:00Z",timestamp_semantics_verified=True,standard_deliverable=True,multiplier=100,side="C",bid=1,ask=1.1,bid_size=2,ask_size=3,strike=470)
    def test_sec_causality(self):
        a=sec_events(self.sec(),"2024-01-02T21:00:00Z")
        self.assertEqual(len(a["records"]),1)
        self.assertFalse(a["records"][0]["market_training_eligible"])
    def test_sec_arrays(self):
        c=self.sec();c["payload"]["filings"]["recent"]["form"]=[]
        with self.assertRaises(ValueError):sec_events(c,"2024-01-03T21:00:00Z")
    def test_sec_bad_cik(self):
        with self.assertRaises(ValueError):capture_sec("../bad")
    def test_fred_vintage(self):
        c=self.fred();self.assertNotIn("fake-secret",json.dumps(c))
        a=fred_observations(c,"2024-01-03T15:00:00Z")
        self.assertEqual([x["value"] for x in a],[3.2,None])
    def test_fred_same_day(self):
        with self.assertRaises(ValueError):fred_observations(self.fred(),"2024-01-02T23:59:00Z")
    def test_fred_incomplete(self):
        c=self.fred();c["payload"]["count"]=3
        with self.assertRaises(ValueError):fred_observations(c,"2024-01-03T15:00:00Z")
    def test_quote_good(self):
        r=quote_record(self.quote(),"2024-01-03T15:01:05Z")
        self.assertEqual(r["quote_age_seconds"],45)
        self.assertFalse(r["execution_verified"])
    def test_quote_future(self):
        with self.assertRaises(ValueError):quote_record(self.quote(),"2024-01-03T15:00:59Z")
    def test_quote_stale(self):
        with self.assertRaises(ValueError):quote_record(self.quote(),"2024-01-03T15:02:00Z")
    def test_quote_bad(self):
        for key,val in [("bid",2),("bid_size",.5),("timestamp_semantics_verified",False),("standard_deliverable",False),("rights_record_id","")]:
            q=self.quote();q[key]=val
            with self.assertRaises(ValueError):quote_record(q,"2024-01-03T15:01:05Z")
if __name__=="__main__":unittest.main()
