"""Render analysis.json into a professional multi-page PDF (reportlab)."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (BaseDocTemplate, Frame, PageTemplate, Paragraph,
                                Spacer, Table, TableStyle, KeepTogether)

INK = colors.HexColor("#1f2937")
MUTED = colors.HexColor("#6b7280")
LINE = colors.HexColor("#e5e7eb")
ACCENT = colors.HexColor("#2563eb")
BAND = colors.HexColor("#f3f4f6")


def _styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    s = {}
    s["title"] = ParagraphStyle("t", parent=base["Title"], fontSize=22, textColor=INK,
                                spaceAfter=2, alignment=TA_LEFT, leading=26)
    s["subtitle"] = ParagraphStyle("st", parent=base["Normal"], fontSize=11,
                                   textColor=MUTED, spaceAfter=10)
    s["h2"] = ParagraphStyle("h2", parent=base["Heading2"], fontSize=14, textColor=INK,
                             spaceBefore=16, spaceAfter=6, leading=17)
    s["body"] = ParagraphStyle("b", parent=base["Normal"], fontSize=10.5, textColor=INK,
                               leading=15, spaceAfter=4)
    s["bullet"] = ParagraphStyle("bu", parent=s["body"], leftIndent=12, bulletIndent=2,
                                 spaceAfter=3)
    s["cell"] = ParagraphStyle("c", parent=base["Normal"], fontSize=9.5, textColor=INK,
                               leading=13)
    s["cellhead"] = ParagraphStyle("ch", parent=s["cell"], textColor=colors.white,
                                   fontName="Helvetica-Bold")
    s["muted"] = ParagraphStyle("m", parent=s["body"], textColor=MUTED, fontSize=10)
    s["note"] = ParagraphStyle("n", parent=s["body"], textColor=colors.HexColor("#92400e"),
                               fontSize=10)
    return s


class _Doc(BaseDocTemplate):
    def __init__(self, path, *, org, title, footer, **kw):
        super().__init__(path, pagesize=A4, topMargin=26 * mm, bottomMargin=20 * mm,
                         leftMargin=18 * mm, rightMargin=18 * mm, **kw)
        self._org, self._title, self._footer = org, title, footer
        frame = Frame(self.leftMargin, self.bottomMargin,
                      self.width, self.height, id="main")
        self.addPageTemplates([PageTemplate(id="p", frames=[frame],
                                            onPage=self._decorate)])

    def _decorate(self, canvas, doc):
        canvas.saveState()
        w, h = A4
        canvas.setFillColor(INK)
        canvas.setFont("Helvetica-Bold", 8.5)
        canvas.drawString(18 * mm, h - 14 * mm, self._org.upper())
        canvas.setFillColor(MUTED)
        canvas.setFont("Helvetica", 8)
        canvas.drawRightString(w - 18 * mm, h - 14 * mm, self._title)
        canvas.setStrokeColor(LINE)
        canvas.setLineWidth(0.6)
        canvas.line(18 * mm, h - 16 * mm, w - 18 * mm, h - 16 * mm)
        canvas.line(18 * mm, 15 * mm, w - 18 * mm, 15 * mm)
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(MUTED)
        canvas.drawString(18 * mm, 11 * mm, self._footer)
        canvas.drawRightString(w - 18 * mm, 11 * mm, f"Page {doc.page}")
        canvas.restoreState()


def _p(text: Any, style) -> Paragraph:
    return Paragraph("" if text is None else str(text), style)


def _link(ref: dict[str, Any] | None, st) -> Paragraph:
    if not ref:
        return _p("&mdash;", st["cell"])
    url = ref.get("permalink")
    label = ref.get("channel") or "open"
    if url:
        return Paragraph(f'<a href="{url}" color="#2563eb">{label}</a>', st["cell"])
    return _p(label, st["cell"])


def _bullets(items, st) -> list:
    if not items:
        return [_p("None recorded this period.", st["muted"])]
    return [Paragraph(str(i), st["bullet"], bulletText="•") for i in items]


def _table(headers, rows, st, col_widths) -> Table:
    data = [[_p(h, st["cellhead"]) for h in headers]] + rows
    t = Table(data, colWidths=col_widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), INK),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, BAND]),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]))
    return t


def _section(title, flows, st) -> list:
    return [KeepTogether([_p(title, st["h2"])] + flows[:1])] + flows[1:] if flows else []


def build_pdf(analysis: dict[str, Any], out_path: str | Path,
              settings: dict[str, Any] | None = None) -> str:
    settings = settings or {}
    pdf_cfg = settings.get("pdf", {})
    st = _styles()
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    period = analysis.get("period", {})
    title = analysis.get("report_title", pdf_cfg.get("title", "Slack Team Digest"))
    doc = _Doc(str(out), org=pdf_cfg.get("org_name", ""), title=title,
               footer=pdf_cfg.get("footer_note", ""))

    story: list = []
    story.append(_p(title, st["title"]))
    gen = analysis.get("generated_at_iso", "")
    gen_h = ""
    if gen:
        try:
            gen_h = datetime.fromisoformat(gen).strftime("%d %B %Y, %H:%M")
        except ValueError:
            gen_h = gen
    story.append(_p(f'{period.get("label", "")} &nbsp;&bull;&nbsp; '
                    f'{period.get("start_iso", "")[:16]} &rarr; {period.get("end_iso", "")[:16]}',
                    st["subtitle"]))

    src = analysis.get("sources", {})
    meta_rows = [[
        _p(f"<b>Generated</b><br/>{gen_h}", st["cell"]),
        _p(f"<b>Messages analysed</b><br/>{analysis.get('messages_analysed', 0)}", st["cell"]),
        _p(f"<b>Channels</b><br/>{len(src.get('channels', []))}", st["cell"]),
        _p(f"<b>DMs / mentions</b><br/>{src.get('dms', 0)} / {src.get('mentions', 0)}", st["cell"]),
    ]]
    mt = Table(meta_rows, colWidths=[42 * mm] * 4)
    mt.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), BAND),
                            ("BOX", (0, 0), (-1, -1), 0.5, LINE),
                            ("INNERGRID", (0, 0), (-1, -1), 0.5, LINE),
                            ("TOPPADDING", (0, 0), (-1, -1), 7),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                            ("LEFTPADDING", (0, 0), (-1, -1), 8)]))
    story.append(mt)
    story.append(Spacer(1, 6))

    story.append(_p("Executive summary", st["h2"]))
    story.append(_p(analysis.get("executive_summary", "No summary available."), st["body"]))

    story.append(_p("Important highlights", st["h2"]))
    story += _bullets(analysis.get("highlights", []), st)

    for key, heading in (("projects", "Project-wise updates"),
                         ("team_members", "Team member updates")):
        rows = analysis.get(key, [])
        story.append(_p(heading, st["h2"]))
        if not rows:
            story.append(_p("None recorded this period.", st["muted"]))
            continue
        for grp in rows:
            name = grp.get("name", "?")
            chan = f' <font color="#6b7280">({grp.get("channel")})</font>' if grp.get("channel") else ""
            story.append(_p(f"<b>{name}</b>{chan}", st["body"]))
            story += _bullets(grp.get("updates", []), st)

    col = doc.width
    def _item_rows(items, cols):
        out_rows = []
        for it in items:
            row = []
            for c in cols:
                if c == "link":
                    row.append(_link(it.get("ref"), st))
                else:
                    row.append(_p(it.get(c, ""), st["cell"]))
            out_rows.append(row)
        return out_rows

    tbl_specs = [
        ("completed", "Completed tasks", ["item", "owner", "link"],
         ["Item", "Owner", "Source"], [col * 0.62, col * 0.22, col * 0.16]),
        ("in_progress", "In-progress tasks", ["item", "owner", "link"],
         ["Item", "Owner", "Source"], [col * 0.62, col * 0.22, col * 0.16]),
        ("pending_actions", "Pending action items", ["item", "owner", "due", "link"],
         ["Action", "Owner", "Due", "Source"], [col * 0.46, col * 0.2, col * 0.18, col * 0.16]),
        ("blockers", "Blockers and risks", ["item", "impact", "link"],
         ["Blocker", "Impact", "Source"], [col * 0.46, col * 0.38, col * 0.16]),
        ("decisions", "Important decisions", ["item", "status", "link"],
         ["Decision", "Status", "Source"], [col * 0.62, col * 0.22, col * 0.16]),
        ("questions", "Questions requiring follow-up", ["item", "asked_by", "link"],
         ["Question", "Asked by", "Source"], [col * 0.62, col * 0.22, col * 0.16]),
    ]
    for key, heading, cols, headers, widths in tbl_specs:
        items = analysis.get(key, [])
        story.append(_p(heading, st["h2"]))
        if not items:
            story.append(_p("None recorded this period.", st["muted"]))
            continue
        for it in items:
            if "status" in cols and "status" not in it and it.get("confirmed") is not None:
                it["status"] = "Confirmed" if it.get("confirmed") else "Proposed"
        story.append(_table(headers, _item_rows(items, cols), st, widths))

    needs = analysis.get("needs_confirmation", [])
    if needs:
        story.append(_p("Items requiring confirmation", st["h2"]))
        story += [Paragraph(str(i), st["note"], bulletText="⚠") for i in needs]

    refs = analysis.get("references", [])
    story.append(_p("Slack references", st["h2"]))
    if not refs:
        story.append(_p("No references captured.", st["muted"]))
    else:
        for r in refs:
            sender = r.get("sender", "")
            chan = r.get("channel", "")
            label = r.get("label", "message")
            url = r.get("permalink")
            meta = " &bull; ".join(x for x in (chan, sender, (r.get("ts", "") or "")[:19]) if x)
            if url:
                story.append(Paragraph(
                    f'<a href="{url}" color="#2563eb">{label}</a> '
                    f'<font color="#6b7280" size="8">{meta}</font>', st["bullet"],
                    bulletText="•"))
            else:
                story.append(Paragraph(f'{label} <font color="#6b7280" size="8">{meta}</font>',
                                       st["bullet"], bulletText="•"))

    doc.build(story)
    return str(out)


def main() -> None:
    import argparse

    p = argparse.ArgumentParser(description="Build the digest PDF from analysis.json")
    p.add_argument("--analysis", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--settings")
    a = p.parse_args()
    analysis = json.loads(Path(a.analysis).read_text(encoding="utf-8"))
    settings = json.loads(Path(a.settings).read_text(encoding="utf-8")) if a.settings else {}
    out = build_pdf(analysis, a.out, settings)
    print(out)


if __name__ == "__main__":
    main()
