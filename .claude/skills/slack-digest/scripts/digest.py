"""slack-digest control CLI: register, review, approve/reject, distribute, status.

Claude (via SKILL.md) handles Slack reads and Gmail sends through MCP; this CLI
owns every stateful, safety-critical decision so it stays deterministic and tested.
All commands print JSON to stdout.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    sys.stdout.reconfigure(encoding="utf-8")  # JSON is utf-8 regardless of OS locale
except AttributeError:
    pass

import config_loader  # noqa: E402
import report_store as store  # noqa: E402
import audit  # noqa: E402
import email_render  # noqa: E402
import time_window  # noqa: E402
from report_store import ReportStateError  # noqa: E402
from config_loader import ConfigError  # noqa: E402


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _conn():
    config_loader.ensure_dirs()
    return store.open_db(config_loader.db_path())


def _emit(obj) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def _fail(code: str, message: str) -> None:
    _emit({"ok": False, "error": code, "message": message})
    sys.exit(1)


def _checksum(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def _new_id(now: datetime) -> str:
    return f"rpt_{now.strftime('%Y%m%d')}_{os.urandom(3).hex()}"


def _load_analysis(report_id: str) -> dict:
    path = config_loader.work_dir() / report_id / "analysis.json"
    if not path.exists():
        raise ConfigError(f"Missing analysis for {report_id}: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


# --- commands --------------------------------------------------------------


def cmd_window(a) -> None:
    settings = config_loader.load_settings()
    tz = a.tz or settings.get("timezone", "Asia/Kolkata")
    _emit(time_window.resolve(a.window, tz=tz, start=a.start, end=a.end))


def cmd_register(a) -> None:
    settings = config_loader.load_settings()
    mode = (a.mode or config_loader.get_mode(settings)).upper()
    if mode not in config_loader.VALID_MODES:
        _fail("BAD_MODE", f"mode must be one of {config_loader.VALID_MODES}")
    pdf = Path(a.pdf)
    if not pdf.exists():
        _fail("PDF_NOT_FOUND", f"PDF not found: {pdf}")
    analysis = json.loads(Path(a.analysis).read_text(encoding="utf-8"))
    now = _now()
    report_id = _new_id(now)

    work = config_loader.work_dir() / report_id
    work.mkdir(parents=True, exist_ok=True)
    shutil.copy2(a.analysis, work / "analysis.json")
    if a.messages and Path(a.messages).exists():
        shutil.copy2(a.messages, work / "messages.json")

    period = analysis.get("period", {})
    expires = now + timedelta(hours=int(settings.get("approval_expiry_hours", 72)))
    conn = _conn()
    report = store.create_report(
        conn, report_id=report_id, created_at=now.isoformat(),
        period_start=period.get("start_iso", ""), period_end=period.get("end_iso", ""),
        window_label=period.get("label", a.window or ""),
        pdf_path=str(pdf.resolve()), pdf_checksum=_checksum(pdf),
        messages_analysed=int(analysis.get("messages_analysed", 0)),
        mode=mode, expires_at=expires.isoformat(),
    )
    audit.record("report_registered", report_id=report_id,
                 detail={"mode": mode, "pdf": report["pdf_path"],
                         "checksum": report["pdf_checksum"],
                         "messages": report["messages_analysed"]})
    _emit({"ok": True, "report_id": report_id, "status": report["status"],
           "mode": mode, "checksum": report["pdf_checksum"],
           "expires_at": report["expires_at"], "pdf_path": report["pdf_path"]})


def cmd_owner_email(a) -> None:
    conn = _conn()
    report = store.get_report(conn, a.id)
    if not report:
        _fail("NOT_FOUND", f"No report {a.id}")
    settings = config_loader.load_settings()
    team = config_loader.load_team()
    analysis = _load_analysis(a.id)
    payload = email_render.render_owner(report, analysis, settings=settings, team=team)
    audit.record("owner_email_rendered", report_id=a.id, actor=payload["to"])
    _emit({"ok": True, **payload})


def cmd_attachment(a) -> None:
    conn = _conn()
    report = store.get_report(conn, a.id)
    if not report:
        _fail("NOT_FOUND", f"No report {a.id}")
    pdf = Path(report["pdf_path"])
    if not pdf.exists():
        _fail("PDF_NOT_FOUND", f"PDF missing: {pdf}")
    import base64
    _emit({"ok": True, "filename": pdf.name, "mimeType": "application/pdf",
           "content": base64.b64encode(pdf.read_bytes()).decode()})


def cmd_mark_review_sent(a) -> None:
    conn = _conn()
    try:
        store.mark_review_sent(conn, a.id, a.message_id or "", _now())
    except ReportStateError as e:
        _fail(e.code, str(e))
    audit.record("owner_review_sent", report_id=a.id,
                 actor=config_loader.owner_email(),
                 detail={"message_id": a.message_id})
    _emit({"ok": True, "report_id": a.id, "status": store.PENDING})


def cmd_approve(a) -> None:
    try:
        actor = config_loader.assert_owner(a.actor)
    except ConfigError as e:
        audit.record("approval_denied", report_id=a.id, actor=a.actor,
                     detail={"reason": "not_owner"})
        _fail("NOT_OWNER", str(e))
    conn = _conn()
    try:
        report = store.approve(conn, a.id, actor, _now())
    except ReportStateError as e:
        audit.record("approval_blocked", report_id=a.id, actor=actor,
                     detail={"code": e.code})
        _fail(e.code, str(e))
    audit.record("report_approved", report_id=a.id, actor=actor)
    _emit({"ok": True, "report_id": a.id, "status": report["status"],
           "approved_by": actor})


def cmd_reject(a) -> None:
    try:
        actor = config_loader.assert_owner(a.actor)
    except ConfigError as e:
        _fail("NOT_OWNER", str(e))
    conn = _conn()
    try:
        report = store.reject(conn, a.id, actor, a.reason or "", _now())
    except ReportStateError as e:
        _fail(e.code, str(e))
    audit.record("report_rejected", report_id=a.id, actor=actor,
                 detail={"reason": a.reason})
    _emit({"ok": True, "report_id": a.id, "status": report["status"]})


def cmd_distribute_plan(a) -> None:
    settings = config_loader.load_settings()
    conn = _conn()
    report = store.get_report(conn, a.id)
    if not report:
        _fail("NOT_FOUND", f"No report {a.id}")
    try:
        config_loader.guard_distribution_mode(report["mode"])
    except ConfigError as e:
        audit.record("distribution_blocked_test_mode", report_id=a.id)
        _fail("TEST_MODE", str(e))
    team = config_loader.load_team()
    recipients = config_loader.enabled_recipients(team)
    if not recipients:
        _fail("NO_RECIPIENTS", "No enabled team members with valid emails configured.")
    try:
        pending = store.plan_distribution(conn, a.id, recipients, _now())
    except ReportStateError as e:
        _fail(e.code, str(e))
    analysis = _load_analysis(a.id)
    out = [email_render.render_team(report, analysis, r, settings=settings, team=team)
           for r in pending]
    audit.record("distribution_planned", report_id=a.id,
                 detail={"count": len(out), "recipients": [r["email"] for r in pending],
                         "skipped": config_loader.skipped_recipients(team)})
    _emit({"ok": True, "report_id": a.id, "count": len(out), "emails": out})


def cmd_record_delivery(a) -> None:
    conn = _conn()
    try:
        store.record_delivery(conn, a.id, a.email, a.name or a.email, a.status.upper(),
                              _now(), error=a.error, message_id=a.message_id)
    except ReportStateError as e:
        _fail(e.code, str(e))
    audit.record("delivery_" + a.status.lower(), report_id=a.id, actor=a.email,
                 detail={"message_id": a.message_id, "error": a.error})
    _emit({"ok": True, "report_id": a.id, "email": a.email.lower(),
           "status": a.status.upper()})


def cmd_finalize(a) -> None:
    conn = _conn()
    emails = [r["email"] for r in config_loader.enabled_recipients()]
    try:
        result = store.finalize_distribution(conn, a.id, emails, _now())
    except ReportStateError as e:
        _fail(e.code, str(e))
    if result["status"] == store.DISTRIBUTED:
        audit.record("report_distributed", report_id=a.id,
                     detail={"delivered": result["delivered"]})
    _emit({"ok": True, "report_id": a.id, **result})


def cmd_status(a) -> None:
    conn = _conn()
    now = _now()
    if a.id:
        report = store.get_report(conn, a.id)
        if not report:
            _fail("NOT_FOUND", f"No report {a.id}")
        report["effective_status"] = store.effective_status(report, now)
        report["deliveries"] = store.deliveries_for(conn, a.id)
        _emit({"ok": True, "report": report})
    else:
        rows = store.list_reports(conn, status=a.filter, now=now)
        _emit({"ok": True, "count": len(rows),
               "reports": [{"report_id": r["report_id"],
                            "status": r.get("effective_status", r["status"]),
                            "mode": r["mode"], "created_at": r["created_at"],
                            "period": r.get("window_label"),
                            "messages": r["messages_analysed"]} for r in rows]})


def cmd_recipients(a) -> None:
    team = config_loader.load_team()
    _emit({"ok": True, "mode": config_loader.get_mode(),
           "owner": config_loader.owner(team),
           "enabled": config_loader.enabled_recipients(team),
           "skipped": config_loader.skipped_recipients(team)})


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="digest")
    sub = p.add_subparsers(dest="cmd", required=True)

    w = sub.add_parser("window"); w.add_argument("--window", default="past24h")
    w.add_argument("--tz"); w.add_argument("--start"); w.add_argument("--end")
    w.set_defaults(fn=cmd_window)

    r = sub.add_parser("register")
    r.add_argument("--analysis", required=True); r.add_argument("--pdf", required=True)
    r.add_argument("--messages"); r.add_argument("--window"); r.add_argument("--mode")
    r.set_defaults(fn=cmd_register)

    oe = sub.add_parser("owner-email"); oe.add_argument("--id", required=True)
    oe.set_defaults(fn=cmd_owner_email)

    at = sub.add_parser("attachment"); at.add_argument("--id", required=True)
    at.set_defaults(fn=cmd_attachment)

    mr = sub.add_parser("mark-review-sent"); mr.add_argument("--id", required=True)
    mr.add_argument("--message-id"); mr.set_defaults(fn=cmd_mark_review_sent)

    ap = sub.add_parser("approve"); ap.add_argument("--id", required=True)
    ap.add_argument("--actor", required=True); ap.set_defaults(fn=cmd_approve)

    rj = sub.add_parser("reject"); rj.add_argument("--id", required=True)
    rj.add_argument("--actor", required=True); rj.add_argument("--reason")
    rj.set_defaults(fn=cmd_reject)

    dp = sub.add_parser("distribute-plan"); dp.add_argument("--id", required=True)
    dp.set_defaults(fn=cmd_distribute_plan)

    rd = sub.add_parser("record-delivery"); rd.add_argument("--id", required=True)
    rd.add_argument("--email", required=True); rd.add_argument("--name")
    rd.add_argument("--status", required=True, choices=["sent", "failed", "SENT", "FAILED"])
    rd.add_argument("--message-id"); rd.add_argument("--error")
    rd.set_defaults(fn=cmd_record_delivery)

    fn = sub.add_parser("finalize-distribution"); fn.add_argument("--id", required=True)
    fn.set_defaults(fn=cmd_finalize)

    stt = sub.add_parser("status"); stt.add_argument("--id"); stt.add_argument("--filter")
    stt.set_defaults(fn=cmd_status)

    rc = sub.add_parser("recipients"); rc.set_defaults(fn=cmd_recipients)
    return p


def main(argv=None) -> None:
    args = build_parser().parse_args(argv)
    try:
        args.fn(args)
    except ConfigError as e:
        _fail("CONFIG_ERROR", str(e))


if __name__ == "__main__":
    main()
