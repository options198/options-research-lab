import unittest
from datetime import datetime, timedelta, timezone
import pandas as pd
from noesis_chart_intelligence import normalize, analyze


def frame_for_session(day, start_utc, count):
    index = [start_utc + timedelta(minutes=5 * i) for i in range(count)]
    rows = []
    for i in range(count):
        price = 100 + i * 0.02
        rows.append({"Open": price, "High": price + 1, "Low": price - 1,
                     "Close": price + 0.5, "Volume": 100 + i})
    return pd.DataFrame(rows, index=index)


class ChartSessionTests(unittest.TestCase):
    def test_after_hours_chart_is_context_not_signal(self):
        opened = datetime(2026, 12, 16, 14, 30, tzinfo=timezone.utc)
        frame = frame_for_session("2026-12-16", opened, 78)
        at = datetime(2026, 12, 16, 21, 5, tzinfo=timezone.utc)
        bars = normalize(frame, at)
        self.assertEqual(len(bars), 78)
        result = analyze(bars, at)
        self.assertEqual(result["status"], "DESCRIPTIVE")
        self.assertEqual(result["session_state"], "AFTER_HOURS")
        self.assertFalse(result["signal_eligible"])

    def test_regular_session_chart_can_be_signal_eligible(self):
        opened = datetime(2026, 12, 16, 14, 30, tzinfo=timezone.utc)
        frame = frame_for_session("2026-12-16", opened, 6)
        at = datetime(2026, 12, 16, 15, 0, tzinfo=timezone.utc)
        bars = normalize(frame, at)
        result = analyze(bars, at)
        self.assertEqual(result["status"], "DESCRIPTIVE")
        self.assertEqual(result["session_state"], "REGULAR")
        self.assertTrue(result["signal_eligible"])

    def test_early_close_excludes_bars_after_actual_close(self):
        starts = [
            datetime(2026, 11, 27, 17, 55, tzinfo=timezone.utc),  # 12:55 ET
            datetime(2026, 11, 27, 18, 0, tzinfo=timezone.utc),   # 13:00 ET
        ]
        frame = pd.DataFrame([
            {"Open": 100, "High": 101, "Low": 99, "Close": 100.5, "Volume": 100},
            {"Open": 100.5, "High": 101.5, "Low": 99.5, "Close": 101, "Volume": 110},
        ], index=starts)
        at = datetime(2026, 11, 27, 18, 5, tzinfo=timezone.utc)
        bars = normalize(frame, at)
        self.assertEqual(len(bars), 1)
        self.assertEqual(bars[0]["end_at"], "2026-11-27T18:00:00+00:00")


if __name__ == "__main__":
    unittest.main()
