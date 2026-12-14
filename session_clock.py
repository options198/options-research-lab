"""Regular US equity-session research clock; not a contract-specific trading calendar."""
from datetime import timedelta, timezone
from functools import lru_cache
import exchange_calendars as xc
import pandas as pd
from event_forecast import stamp

class EquitySessionClock:
    basis = 'XNYS_REGULAR_TRADING_MINUTES_V1'
    horizons = (60,390,780)
    def __init__(self):
        self.calendar = xc.get_calendar('XNYS')
    @lru_cache(maxsize=32768)
    def end(self, decision, minutes):
        if not isinstance(minutes,int) or isinstance(minutes,bool) or not 1<=minutes<=10000:
            raise ValueError('invalid trading minutes')
        at=stamp(decision) if isinstance(decision,str) else decision
        if at.utcoffset() is None or at.second or at.microsecond:
            raise ValueError('aware minute-aligned decision required')
        at=at.astimezone(timezone.utc)
        # Use local date for session label; holidays/weekends cannot be entries.
        date=pd.Timestamp(at).tz_convert('America/New_York').date().isoformat()
        if not self.calendar.is_session(date): raise ValueError('decision outside regular session')
        opened=self.calendar.session_open(date).to_pydatetime()
        closed=self.calendar.session_close(date).to_pydatetime()
        if not opened<=at<closed: raise ValueError('decision outside regular session')
        cursor=at; session=pd.Timestamp(date)
        remaining=minutes
        while True:
            closed=self.calendar.session_close(session).to_pydatetime()
            capacity=int((closed-cursor).total_seconds()/60)
            if remaining<=capacity: return cursor+timedelta(minutes=remaining)
            remaining-=capacity
            session=self.calendar.next_session(session)
            cursor=self.calendar.session_open(session).to_pydatetime()
    def is_open(self, instant):
        at=stamp(instant) if isinstance(instant,str) else instant
        if at.utcoffset() is None: raise ValueError("aware quote time required")
        date=pd.Timestamp(at).tz_convert("America/New_York").date().isoformat()
        return bool(self.calendar.is_session(date) and self.calendar.session_open(date)<=at<self.calendar.session_close(date))
    def grid(self, decision, minutes):
        return [self.end(decision,i) for i in range(1,minutes+1)]
