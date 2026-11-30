"""Resolve a named reporting window to exact Slack ts bounds. Deterministic/testable."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

WINDOWS = ("past24h", "today", "yesterday", "weekly", "custom")


def _tz(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except Exception as exc:  # noqa: BLE001
        raise ValueError(
            f"Unknown timezone {name!r}. On Windows install the 'tzdata' package."
        ) from exc


def resolve(window: str, *, tz: str = "Asia/Kolkata", now: datetime | None = None,
            start: str | None = None, end: str | None = None) -> dict:
    """Return window bounds as unix ts (for Slack) plus ISO labels (for the report).

    `now` is injectable for tests. `start`/`end` (YYYY-MM-DD) are used when window=custom.
    """
    zone = _tz(tz)
    now = now.astimezone(zone) if now else datetime.now(zone)
    window = window.lower()
    if window not in WINDOWS:
        raise ValueError(f"window must be one of {WINDOWS}, got {window!r}")

    if window == "past24h":
        end_dt = now
        start_dt = now - timedelta(hours=24)
        label = "Past 24 hours"
    elif window == "today":
        start_dt = now.replace(hour=0, minute=0, second=0, microsecond=0)
        end_dt = now
        label = "Today"
    elif window == "yesterday":
        midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
        start_dt = midnight - timedelta(days=1)
        end_dt = midnight
        label = "Yesterday"
    elif window == "weekly":
        end_dt = now
        start_dt = now - timedelta(days=7)
        label = "Last 7 days"
    else:  # custom
        if not start or not end:
            raise ValueError("custom window requires --start and --end (YYYY-MM-DD)")
        start_dt = datetime.strptime(start, "%Y-%m-%d").replace(tzinfo=zone)
        end_dt = (datetime.strptime(end, "%Y-%m-%d").replace(tzinfo=zone)
                  + timedelta(days=1))
        label = f"{start} to {end}"

    return {
        "window": window,
        "label": label,
        "timezone": tz,
        "oldest": f"{start_dt.timestamp():.6f}",
        "latest": f"{end_dt.timestamp():.6f}",
        "period_start_iso": start_dt.isoformat(),
        "period_end_iso": end_dt.isoformat(),
        "date_stamp": end_dt.strftime("%Y-%m-%d"),
    }


if __name__ == "__main__":
    import argparse
    import json

    p = argparse.ArgumentParser(description="Resolve a reporting window to Slack ts bounds.")
    p.add_argument("--window", default="past24h", choices=WINDOWS)
    p.add_argument("--tz", default="Asia/Kolkata")
    p.add_argument("--start")
    p.add_argument("--end")
    a = p.parse_args()
    print(json.dumps(resolve(a.window, tz=a.tz, start=a.start, end=a.end), indent=2))
