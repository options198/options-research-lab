"""Optional Databento estimate only. No timeseries, subscription or order calls."""
import argparse
import json
from datetime import date, datetime, time

from astronaut_positioning import SYMBOLS, NY


def requests(day):
    common = dict(start=datetime.combine(day,time(9,30),NY).isoformat(),
                  end=datetime.combine(day,time(16),NY).isoformat())
    return [
        dict(common,dataset="OPRA.PILLAR",schema="tcbbo",stype_in="parent",
             symbols=[s+".OPT" for s in SYMBOLS]),
        dict(common,dataset="XNAS.ITCH",schema="ohlcv-1m",stype_in="raw_symbol",
             symbols=list(SYMBOLS)),
    ]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("date",type=date.fromisoformat)
    parser.add_argument("--estimate",action="store_true")
    args = parser.parse_args()
    plans = requests(args.date)
    print(json.dumps(plans,indent=2))
    if args.estimate:
        import databento
        client = databento.Historical()
        for plan in plans:
            print(plan["dataset"],"estimated USD",client.metadata.get_cost(**plan))
