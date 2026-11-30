# Architecture

## Principle

Claude-driven I/O where a connector is required; deterministic Python everywhere a
decision must be reliable and testable.

- **Claude (via MCP)** does what only an authenticated connector can: read Slack and
  send Gmail. It also does the language work: analysing messages into structured data.
- **Python CLI (`scripts/`)** owns every stateful, safety-critical decision: report
  identity + checksum, the approval state machine, duplicate/expiry guards, recipient
  validation, email rendering, PDF generation, and the audit trail.

This split means the guarantees ("never distribute without approval", "owner-only",
"no duplicates") are enforced by code with unit tests, not by prompt adherence.

## Data flow

```
                 ┌─────────────────────────── Claude (SKILL.md) ───────────────────────────┐
  Slack MCP ───► collect ──► normalise ──► work/collection-<date>.json                      │
                                                   │                                         │
                                          analyse (group, dedupe, cite)                      │
                                                   ▼                                         │
                                        work/analysis-<date>.json                            │
                                                   │                                         │
  generate_pdf.py ◄────────────────────────────────┘                                        │
        │ reports/YYYY/MM/DD/slack-digest-<date>.pdf                                         │
        ▼                                                                                    │
  digest.py register ──► state/digest.db  (status=PENDING_APPROVAL, checksum, expiry)        │
        │                                                                                    │
  digest.py owner-email + attachment ──► Gmail MCP send ──► owner  (mark-review-sent)  ◄─────┘
        │
        ▼   owner runs /slack-digest approve <ID>
  digest.py approve (owner-only, not expired/rejected) ──► status=APPROVED
        │
        ▼   PRODUCTION only
  digest.py distribute-plan (enabled, valid, not-yet-sent) ──► per-recipient Gmail sends
        │                                            record-delivery (sent/failed)
        ▼
  digest.py finalize-distribution ──► status=DISTRIBUTED (only when all enabled sent)

  Every transition ──► logs/audit.jsonl
```

## Components

| File | Responsibility |
|---|---|
| `config_loader.py` | Paths, config load, `get_mode`, `assert_owner`, `guard_distribution_mode`, recipient filtering |
| `validate_recipients.py` | Email validation; placeholder rejection |
| `time_window.py` | Named window → unix ts bounds + ISO labels (timezone-aware) |
| `report_store.py` | SQLite state machine: create/approve/reject/plan/record/finalize + guards |
| `generate_pdf.py` | reportlab PDF: header/footer, page numbers, clickable links, tables |
| `email_render.py` | Owner-review + team-distribution email payloads from templates |
| `audit.py` | Append-only JSONL audit trail |
| `digest.py` | CLI tying it together; the surface `SKILL.md` calls |

## State & statuses

`PENDING_APPROVAL → APPROVED → DISTRIBUTED`, with `REJECTED` from pending/approved and
a derived `EXPIRED` once a pending report passes `approval_expiry_hours`. Deliveries are
tracked per `(report_id, email)` so a report flips to `DISTRIBUTED` only when every
enabled recipient has a `SENT` row; failed sends are retried without re-sending the ones
that already succeeded.

## Why the connectors, not raw API tokens

The Slack and Gmail connectors are authorized through claude.ai with OAuth. Using them
means no bot tokens, OAuth secrets, or passwords are stored in this repo — satisfying
the "no hardcoded credentials" requirement structurally. The trade-off is that
scheduled/headless runs must also have those connectors available; see
`scheduler-setup.md`.
