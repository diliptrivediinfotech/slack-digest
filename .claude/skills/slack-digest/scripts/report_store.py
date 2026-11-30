"""Report registry and approval state machine (SQLite).

State transitions:
    PENDING_APPROVAL --approve--> APPROVED --distribute--> DISTRIBUTED
    PENDING_APPROVAL --reject--> REJECTED
    APPROVED         --reject--> REJECTED        (not yet distributed)
    PENDING_APPROVAL --(expiry)--> EXPIRED        (derived; blocks approval)

Every guard that protects distribution lives here so it can be unit-tested
without Slack, Gmail, or the filesystem.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

PENDING = "PENDING_APPROVAL"
APPROVED = "APPROVED"
REJECTED = "REJECTED"
DISTRIBUTED = "DISTRIBUTED"
EXPIRED = "EXPIRED"

SENT = "SENT"
FAILED = "FAILED"


class ReportStateError(Exception):
    """A requested transition is not allowed. `code` is a stable machine token."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _parse(ts: str) -> datetime:
    return datetime.fromisoformat(ts)


def open_db(path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    init_db(conn)
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS reports (
            report_id        TEXT PRIMARY KEY,
            created_at       TEXT NOT NULL,
            period_start     TEXT,
            period_end       TEXT,
            window_label     TEXT,
            pdf_path         TEXT,
            pdf_checksum     TEXT,
            messages_analysed INTEGER DEFAULT 0,
            mode             TEXT NOT NULL,
            status           TEXT NOT NULL,
            expires_at       TEXT,
            review_sent_at   TEXT,
            approved_at      TEXT,
            approved_by      TEXT,
            rejected_at      TEXT,
            rejected_by      TEXT,
            reject_reason    TEXT,
            distributed_at   TEXT
        );
        CREATE TABLE IF NOT EXISTS deliveries (
            report_id   TEXT NOT NULL,
            email       TEXT NOT NULL,
            name        TEXT,
            status      TEXT NOT NULL,
            error       TEXT,
            message_id  TEXT,
            attempted_at TEXT NOT NULL,
            PRIMARY KEY (report_id, email),
            FOREIGN KEY (report_id) REFERENCES reports(report_id)
        );
        """
    )
    conn.commit()


def _row(r: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(r) if r is not None else None


def get_report(conn: sqlite3.Connection, report_id: str) -> dict[str, Any] | None:
    cur = conn.execute("SELECT * FROM reports WHERE report_id = ?", (report_id,))
    return _row(cur.fetchone())


def _require(conn: sqlite3.Connection, report_id: str) -> dict[str, Any]:
    r = get_report(conn, report_id)
    if r is None:
        raise ReportStateError("NOT_FOUND", f"No report with id {report_id!r}")
    return r


def effective_status(report: dict[str, Any], now: datetime) -> str:
    """Observed status, deriving EXPIRED for a pending report past its expiry."""
    if report["status"] == PENDING and report.get("expires_at"):
        if now > _parse(report["expires_at"]):
            return EXPIRED
    return report["status"]


def list_reports(conn: sqlite3.Connection, status: str | None = None,
                 now: datetime | None = None) -> list[dict[str, Any]]:
    cur = conn.execute("SELECT * FROM reports ORDER BY created_at DESC")
    rows = [dict(r) for r in cur.fetchall()]
    if now is not None:
        for r in rows:
            r["effective_status"] = effective_status(r, now)
    if status:
        key = "effective_status" if now is not None else "status"
        rows = [r for r in rows if r.get(key) == status]
    return rows


def create_report(conn: sqlite3.Connection, *, report_id: str, created_at: str,
                  period_start: str, period_end: str, window_label: str,
                  pdf_path: str, pdf_checksum: str, messages_analysed: int,
                  mode: str, expires_at: str) -> dict[str, Any]:
    if get_report(conn, report_id) is not None:
        raise ReportStateError("DUPLICATE_ID", f"Report {report_id!r} already exists")
    conn.execute(
        """
        INSERT INTO reports (report_id, created_at, period_start, period_end,
            window_label, pdf_path, pdf_checksum, messages_analysed, mode, status,
            expires_at)
        VALUES (?,?,?,?,?,?,?,?,?,?,?)
        """,
        (report_id, created_at, period_start, period_end, window_label, pdf_path,
         pdf_checksum, messages_analysed, mode, PENDING, expires_at),
    )
    conn.commit()
    return _require(conn, report_id)


def mark_review_sent(conn: sqlite3.Connection, report_id: str, message_id: str,
                     now: datetime) -> dict[str, Any]:
    _require(conn, report_id)
    conn.execute("UPDATE reports SET review_sent_at = ? WHERE report_id = ?",
                 (now.isoformat(), report_id))
    conn.commit()
    return _require(conn, report_id)


def approve(conn: sqlite3.Connection, report_id: str, actor: str,
            now: datetime) -> dict[str, Any]:
    r = _require(conn, report_id)
    st = effective_status(r, now)
    if st == APPROVED:
        raise ReportStateError("ALREADY_APPROVED", f"{report_id} is already approved")
    if st == REJECTED:
        raise ReportStateError("ALREADY_REJECTED", f"{report_id} was rejected")
    if st == DISTRIBUTED:
        raise ReportStateError("ALREADY_DISTRIBUTED", f"{report_id} was distributed")
    if st == EXPIRED:
        raise ReportStateError(
            "EXPIRED", f"{report_id} expired at {r['expires_at']} and cannot be approved")
    if st != PENDING:
        raise ReportStateError("INVALID_STATE", f"{report_id} is {st}")
    conn.execute(
        "UPDATE reports SET status=?, approved_at=?, approved_by=? WHERE report_id=?",
        (APPROVED, now.isoformat(), actor, report_id),
    )
    conn.commit()
    return _require(conn, report_id)


def reject(conn: sqlite3.Connection, report_id: str, actor: str, reason: str,
           now: datetime) -> dict[str, Any]:
    r = _require(conn, report_id)
    st = effective_status(r, now)
    if st == DISTRIBUTED:
        raise ReportStateError("ALREADY_DISTRIBUTED",
                               f"{report_id} was distributed and cannot be rejected")
    if st == REJECTED:
        raise ReportStateError("ALREADY_REJECTED", f"{report_id} is already rejected")
    conn.execute(
        "UPDATE reports SET status=?, rejected_at=?, rejected_by=?, reject_reason=? "
        "WHERE report_id=?",
        (REJECTED, now.isoformat(), actor, reason, report_id),
    )
    conn.commit()
    return _require(conn, report_id)


def deliveries_for(conn: sqlite3.Connection, report_id: str) -> list[dict[str, Any]]:
    cur = conn.execute("SELECT * FROM deliveries WHERE report_id=? ORDER BY email",
                       (report_id,))
    return [dict(r) for r in cur.fetchall()]


def _sent_emails(conn: sqlite3.Connection, report_id: str) -> set[str]:
    return {d["email"] for d in deliveries_for(conn, report_id) if d["status"] == SENT}


def plan_distribution(conn: sqlite3.Connection, report_id: str,
                      recipients: Iterable[dict[str, str]],
                      now: datetime) -> list[dict[str, str]]:
    """Recipients still needing a send. Raises unless the report is APPROVED.

    Already-SENT recipients are filtered out — this is the duplicate-send guard.
    """
    r = _require(conn, report_id)
    st = effective_status(r, now)
    if st == DISTRIBUTED:
        raise ReportStateError("ALREADY_DISTRIBUTED", f"{report_id} already distributed")
    if st == REJECTED:
        raise ReportStateError("ALREADY_REJECTED", f"{report_id} was rejected")
    if st == EXPIRED:
        raise ReportStateError("EXPIRED", f"{report_id} expired without approval")
    if st != APPROVED:
        raise ReportStateError(
            "NOT_APPROVED",
            f"{report_id} is {st}; distribution requires explicit owner approval first")
    already = _sent_emails(conn, report_id)
    return [rc for rc in recipients if rc["email"].lower() not in already]


def record_delivery(conn: sqlite3.Connection, report_id: str, email: str, name: str,
                    status: str, now: datetime, error: str | None = None,
                    message_id: str | None = None) -> dict[str, Any]:
    _require(conn, report_id)
    if status not in (SENT, FAILED):
        raise ReportStateError("BAD_DELIVERY_STATUS", f"status must be SENT/FAILED")
    conn.execute(
        """
        INSERT INTO deliveries (report_id, email, name, status, error, message_id, attempted_at)
        VALUES (?,?,?,?,?,?,?)
        ON CONFLICT(report_id, email) DO UPDATE SET
            status=excluded.status, error=excluded.error,
            message_id=excluded.message_id, attempted_at=excluded.attempted_at,
            name=excluded.name
        """,
        (report_id, email.lower(), name, status, error, message_id, now.isoformat()),
    )
    conn.commit()
    return {"report_id": report_id, "email": email.lower(), "status": status}


def finalize_distribution(conn: sqlite3.Connection, report_id: str,
                          enabled_emails: Iterable[str],
                          now: datetime) -> dict[str, Any]:
    """Flip to DISTRIBUTED only when every enabled recipient has a SENT delivery."""
    r = _require(conn, report_id)
    st = effective_status(r, now)
    if st not in (APPROVED, DISTRIBUTED):
        raise ReportStateError("NOT_APPROVED",
                               f"{report_id} is {st}; cannot finalize distribution")
    want = {e.lower() for e in enabled_emails}
    sent = _sent_emails(conn, report_id)
    pending = sorted(want - sent)
    if want and not pending and st != DISTRIBUTED:
        conn.execute("UPDATE reports SET status=?, distributed_at=? WHERE report_id=?",
                     (DISTRIBUTED, now.isoformat(), report_id))
        conn.commit()
    final = _require(conn, report_id)
    return {
        "status": final["status"],
        "delivered": sorted(sent),
        "pending": pending,
        "failed": sorted(d["email"] for d in deliveries_for(conn, report_id)
                         if d["status"] == FAILED),
    }
