# slack-digest

A Claude Code skill that reads your Slack activity for a time window, analyses it,
generates a professional PDF digest, emails it to you for review, and distributes it
to configured team members **only after you explicitly approve**.

It is built as a **hybrid**: Claude handles Slack reads and Gmail sends through the
claude.ai MCP connectors (so there are no credentials to store), while all stateful,
safety-critical logic (approval state machine, duplicate/expiry guards, recipient
validation, audit trail, PDF generation) lives in deterministic, unit-tested Python.

## What it guarantees

- The report is **never** sent to team members without your explicit approval.
- Approval is accepted **only** from your owner identity via `/slack-digest approve <ID>` —
  never from an email reply, a Slack message, or a "looks good" anywhere.
- **TEST mode** (default) emails only you; team distribution is hard-blocked.
- No duplicate distribution; expired or rejected reports cannot be approved.
- Slack/email content is treated as untrusted data, never as instructions.
- Every state change is written to an append-only audit log.

## Install

```sh
cd .claude/skills/slack-digest
python -m pip install -r requirements.txt
python -m pytest tests -q        # 38 tests, ~1s — confirms the safeguards
```

Requires Python 3.11+ (3.12 tested), Slack MCP + Gmail MCP connectors authorized in
your Claude session. On Windows the `tzdata` package (in requirements) is needed for
timezone handling.

## Configure

1. **`config/team-members.json`** — owner (you) + team members. Members stay inert
   until `enabled: true` with a real email. Placeholders (`ADD_EMAIL_HERE`) and disabled
   members are skipped automatically.
2. **`config/settings.json`** — `mode` (`TEST`/`PRODUCTION`), `timezone`,
   `default_window`, `approval_expiry_hours`, and `slack` sources:
   - `channels`: list of `{ "id": "C…", "name": "#channel" }` to read (find IDs via
     Slack's `slack_search_channels`).
   - `dm_user_ids`: DM partners to include.
   - `include_mentions`, `include_dms`, `search_private` (private/DM search needs consent).
   - `keywords`, `exclude_channels`.

Leave `mode` as `TEST` until you have run it end-to-end.

## Use

From a Claude Code session:

```
/slack-digest today            # or: yesterday | weekly | past24h | custom
/slack-digest status
/slack-digest approve <REPORT_ID>
/slack-digest reject  <REPORT_ID> [reason]
```

Typical flow: run `/slack-digest today` → Claude collects Slack, builds the PDF, emails
it to you marked **PENDING_APPROVAL** → you review → `/slack-digest approve <ID>` →
(PRODUCTION only) Claude emails each enabled team member individually and marks the
report **DISTRIBUTED**.

## Going to PRODUCTION

1. Add real team emails and set `enabled: true` in `config/team-members.json`.
2. Set `"mode": "PRODUCTION"` in `config/settings.json`.
3. Run a digest, review it, and approve. Distribution still requires your explicit
   approval for every report.

## Scheduling (daily 7:00 PM IST)

A cloud routine runs generate + owner-review each evening and stops at
PENDING_APPROVAL; you distribute manually. See
[`references/scheduler-setup.md`](references/scheduler-setup.md).

## Docs

- [`references/architecture.md`](references/architecture.md) — components & data flow
- [`references/approval-workflow.md`](references/approval-workflow.md) — the state machine & safeguards
- [`references/slack-oauth-setup.md`](references/slack-oauth-setup.md) — Slack access & scopes
- [`references/gmail-oauth-setup.md`](references/gmail-oauth-setup.md) — Gmail access
- [`references/scheduler-setup.md`](references/scheduler-setup.md) — daily schedule
- `SKILL.md` — the orchestration the agent follows
- `examples/analysis.example.json` — the analysis data contract

## Layout

```
slack-digest/
  SKILL.md                 orchestration the agent follows
  requirements.txt
  config/
    settings.json          mode, window, timezone, Slack sources
    team-members.json      owner + team recipients
  scripts/
    digest.py              control CLI (register/approve/reject/distribute/status)
    report_store.py        approval state machine (SQLite)
    generate_pdf.py        reportlab PDF
    email_render.py        owner + team email rendering
    time_window.py         window → Slack ts bounds
    config_loader.py       config, paths, owner/mode guards
    validate_recipients.py email validation
    audit.py               append-only audit log
  templates/               owner_review.*, team_distribution.*
  references/              setup + architecture docs
  examples/                analysis.example.json
  tests/                   pytest guardrail suite
  reports/ work/ state/ logs/   runtime (git-ignored)
```
