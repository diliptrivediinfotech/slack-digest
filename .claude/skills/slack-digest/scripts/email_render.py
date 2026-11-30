"""Render owner-review and team-distribution emails from a report + analysis."""
from __future__ import annotations

import html
from datetime import datetime
from string import Template
from typing import Any

import config_loader


def _tpl(name: str, ext: str) -> Template:
    path = config_loader.templates_dir() / f"{name}.{ext}"
    return Template(path.read_text(encoding="utf-8"))


def _human_date(iso: str | None) -> str:
    if not iso:
        return ""
    try:
        return datetime.fromisoformat(iso).strftime("%d %B %Y")
    except ValueError:
        return iso[:10]


def _highlights_html(items: list[str]) -> str:
    if not items:
        return "<li>No notable highlights in this period.</li>"
    return "".join(f"<li>{html.escape(str(i))}</li>" for i in items[:12])


def _highlights_text(items: list[str]) -> str:
    if not items:
        return "  - No notable highlights in this period."
    return "\n".join(f"  - {i}" for i in items[:12])


def _subject(pattern: str, report: dict[str, Any], analysis: dict[str, Any]) -> str:
    date = _human_date(report.get("period_end") or analysis.get("period", {}).get("end_iso"))
    return pattern.format(date=date)


def render_owner(report: dict[str, Any], analysis: dict[str, Any], *,
                 settings: dict[str, Any], team: dict[str, Any]) -> dict[str, Any]:
    owner = config_loader.owner(team)
    pdf = settings.get("pdf", {})
    email_cfg = settings.get("email", {})
    highlights = analysis.get("highlights", [])
    mapping = {
        "org_name": pdf.get("org_name", ""),
        "report_title": analysis.get("report_title", pdf.get("title", "Slack Team Digest")),
        "owner_name": owner["name"],
        "period_label": analysis.get("period", {}).get("label", report.get("window_label", "")),
        "period_start": _human_date(report.get("period_start")),
        "period_end": _human_date(report.get("period_end")),
        "generated_at": _human_date(report.get("created_at")),
        "messages_analysed": str(report.get("messages_analysed", 0)),
        "report_id": report["report_id"],
        "expires_at": _human_date(report.get("expires_at")),
        "mode": report.get("mode", "TEST"),
        "highlights_html": _highlights_html(highlights),
        "highlights_text": _highlights_text(highlights),
    }
    return {
        "to": owner["email"],
        "subject": _subject(email_cfg.get("owner_subject", "Slack Team Digest - {date} - Approval Required"), report, analysis),
        "html": _tpl(email_cfg.get("owner_template", "owner_review"), "html").safe_substitute(mapping),
        "text": _tpl(email_cfg.get("owner_template", "owner_review"), "txt").safe_substitute(mapping),
        "attachment_path": report.get("pdf_path"),
    }


def render_team(report: dict[str, Any], analysis: dict[str, Any],
                recipient: dict[str, str], *, settings: dict[str, Any],
                team: dict[str, Any]) -> dict[str, Any]:
    owner = config_loader.owner(team)
    pdf = settings.get("pdf", {})
    email_cfg = settings.get("email", {})
    highlights = analysis.get("highlights", [])
    mapping = {
        "org_name": pdf.get("org_name", ""),
        "report_title": analysis.get("report_title", pdf.get("title", "Slack Team Digest")),
        "recipient_name": recipient.get("name", recipient["email"]),
        "owner_name": owner["name"],
        "period_label": analysis.get("period", {}).get("label", report.get("window_label", "")),
        "generated_at": _human_date(report.get("created_at")),
        "summary": analysis.get("executive_summary", "Please find the latest team digest attached."),
        "highlights_html": _highlights_html(highlights),
        "highlights_text": _highlights_text(highlights),
    }
    return {
        "to": recipient["email"],
        "subject": _subject(email_cfg.get("team_subject", "Slack Team Digest - {date}"), report, analysis),
        "html": _tpl(email_cfg.get("team_template", "team_distribution"), "html").safe_substitute(mapping),
        "text": _tpl(email_cfg.get("team_template", "team_distribution"), "txt").safe_substitute(mapping),
        "attachment_path": report.get("pdf_path"),
    }
