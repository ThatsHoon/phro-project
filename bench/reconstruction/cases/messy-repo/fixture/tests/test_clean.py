from datetime import datetime, timedelta
from clean import drop_gaps


def test_drop_gaps():
    t = datetime(2026, 1, 1)
    rows = [{"ts": t, "value": 1}, {"ts": t + timedelta(seconds=10), "value": 2}, {"ts": t + timedelta(hours=1), "value": 3}]
    assert len(drop_gaps(rows)) == 2
