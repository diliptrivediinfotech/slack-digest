from datetime import datetime, timedelta, timezone

import pytest

import report_store as store
from report_store import ReportStateError


def _now():
    return datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)


@pytest.fixture
def conn(tmp_path):
    return store.open_db(tmp_path / "t.db")


def _make(conn, now=None, mode="PRODUCTION", expires_hours=72):
    now = now or _now()
    return store.create_report(
        conn, report_id="rpt_test_1", created_at=now.isoformat(),
        period_start="2026-11-29T19:00:00", period_end="2026-11-30T19:00:00",
        window_label="Past 24 hours", pdf_path="/tmp/x.pdf", pdf_checksum="abc",
        messages_analysed=10, mode=mode,
        expires_at=(now + timedelta(hours=expires_hours)).isoformat())


def test_create_starts_pending(conn):
    r = _make(conn)
    assert r["status"] == store.PENDING


def test_duplicate_id_rejected(conn):
    _make(conn)
    with pytest.raises(ReportStateError) as e:
        _make(conn)
    assert e.value.code == "DUPLICATE_ID"


def test_approve_then_double_approve_blocked(conn):
    _make(conn)
    store.approve(conn, "rpt_test_1", "dilip@x.com", _now())
    with pytest.raises(ReportStateError) as e:
        store.approve(conn, "rpt_test_1", "dilip@x.com", _now())
    assert e.value.code == "ALREADY_APPROVED"


def test_reject_blocks_later_approval(conn):
    _make(conn)
    store.reject(conn, "rpt_test_1", "dilip@x.com", "not useful", _now())
    with pytest.raises(ReportStateError) as e:
        store.approve(conn, "rpt_test_1", "dilip@x.com", _now())
    assert e.value.code == "ALREADY_REJECTED"


def test_expired_report_cannot_be_approved(conn):
    _make(conn, expires_hours=1)
    later = _now() + timedelta(hours=3)
    with pytest.raises(ReportStateError) as e:
        store.approve(conn, "rpt_test_1", "dilip@x.com", later)
    assert e.value.code == "EXPIRED"


def test_distribution_requires_approval(conn):
    _make(conn)
    with pytest.raises(ReportStateError) as e:
        store.plan_distribution(conn, "rpt_test_1", [{"email": "a@x.com"}], _now())
    assert e.value.code == "NOT_APPROVED"


def test_plan_excludes_already_sent(conn):
    _make(conn)
    store.approve(conn, "rpt_test_1", "dilip@x.com", _now())
    store.record_delivery(conn, "rpt_test_1", "a@x.com", "A", store.SENT, _now())
    pending = store.plan_distribution(
        conn, "rpt_test_1", [{"email": "a@x.com"}, {"email": "b@x.com"}], _now())
    assert [p["email"] for p in pending] == ["b@x.com"]


def test_finalize_only_when_all_sent(conn):
    _make(conn)
    store.approve(conn, "rpt_test_1", "dilip@x.com", _now())
    store.record_delivery(conn, "rpt_test_1", "a@x.com", "A", store.SENT, _now())
    res = store.finalize_distribution(conn, "rpt_test_1", ["a@x.com", "b@x.com"], _now())
    assert res["status"] == store.APPROVED and res["pending"] == ["b@x.com"]
    store.record_delivery(conn, "rpt_test_1", "b@x.com", "B", store.SENT, _now())
    res = store.finalize_distribution(conn, "rpt_test_1", ["a@x.com", "b@x.com"], _now())
    assert res["status"] == store.DISTRIBUTED


def test_failed_delivery_does_not_distribute(conn):
    _make(conn)
    store.approve(conn, "rpt_test_1", "dilip@x.com", _now())
    store.record_delivery(conn, "rpt_test_1", "a@x.com", "A", store.FAILED, _now(),
                          error="bounce")
    res = store.finalize_distribution(conn, "rpt_test_1", ["a@x.com"], _now())
    assert res["status"] == store.APPROVED
    assert res["failed"] == ["a@x.com"]


def test_distributed_cannot_be_rejected(conn):
    _make(conn)
    store.approve(conn, "rpt_test_1", "dilip@x.com", _now())
    store.record_delivery(conn, "rpt_test_1", "a@x.com", "A", store.SENT, _now())
    store.finalize_distribution(conn, "rpt_test_1", ["a@x.com"], _now())
    with pytest.raises(ReportStateError) as e:
        store.reject(conn, "rpt_test_1", "dilip@x.com", "too late", _now())
    assert e.value.code == "ALREADY_DISTRIBUTED"


def test_retry_failed_then_distribute(conn):
    _make(conn)
    store.approve(conn, "rpt_test_1", "dilip@x.com", _now())
    store.record_delivery(conn, "rpt_test_1", "a@x.com", "A", store.FAILED, _now(),
                          error="timeout")
    store.record_delivery(conn, "rpt_test_1", "a@x.com", "A", store.SENT, _now())
    res = store.finalize_distribution(conn, "rpt_test_1", ["a@x.com"], _now())
    assert res["status"] == store.DISTRIBUTED
