from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

import time_window


IST = ZoneInfo("Asia/Kolkata")


def test_past24h_is_24h_span():
    now = datetime(2026, 11, 30, 19, 0, tzinfo=IST)
    w = time_window.resolve("past24h", tz="Asia/Kolkata", now=now)
    span = float(w["latest"]) - float(w["oldest"])
    assert abs(span - 86400) < 1
    assert w["label"] == "Past 24 hours"
    assert w["date_stamp"] == "2026-11-30"


def test_yesterday_bounds():
    now = datetime(2026, 11, 30, 19, 0, tzinfo=IST)
    w = time_window.resolve("yesterday", tz="Asia/Kolkata", now=now)
    start = datetime.fromisoformat(w["period_start_iso"])
    end = datetime.fromisoformat(w["period_end_iso"])
    assert start.hour == 0 and end.hour == 0
    assert (end - start).days == 1


def test_custom_requires_dates():
    with pytest.raises(ValueError):
        time_window.resolve("custom", tz="Asia/Kolkata")


def test_bad_window_rejected():
    with pytest.raises(ValueError):
        time_window.resolve("lastmonth", tz="Asia/Kolkata")
