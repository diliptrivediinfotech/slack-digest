# Scheduler setup — daily digest at 7:00 PM IST

The schedule automates **generation and owner review only** (Stages 1–4). It stops at
`PENDING_APPROVAL` and **never approves or distributes**. You distribute manually with
`/slack-digest approve <ID>` after reviewing the emailed PDF. This keeps the mandatory
approval gate intact under automation.

- **When:** 19:00 Asia/Kolkata daily = `30 13 * * *` UTC (cron), or `0 19 * * *` with
  timezone `Asia/Kolkata` if the scheduler takes a timezone.
- **Window:** `past24h` (rolling last 24 hours).

## Option A — Claude cloud routine (recommended)

Create a scheduled cloud agent with the `/schedule` skill (or `schedule` command). The
routine's instruction:

```
Run the slack-digest skill for the past 24 hours: /slack-digest past24h
Generate the PDF and email it to the owner for approval, then STOP at PENDING_APPROVAL.
Do NOT approve or distribute. Report the new report ID.
```

Schedule: daily, `30 13 * * *` UTC (= 7:00 PM IST).

### Important caveat — connector availability

The Slack and Gmail connectors are authorized interactively through claude.ai. A
headless/cloud scheduled run **may not** inherit that authorization. Before relying on
the routine:

1. Let it fire once (or trigger a test run).
2. Check it actually read Slack and sent the owner email (look for the PENDING_APPROVAL
   email and a new report via `/slack-digest status`).
3. If the run reports it could not reach Slack/Gmail, use Option B instead.

The skill is instructed to **fail loudly** — if a scheduled run cannot reach the
connectors, it emails the owner that generation failed rather than silently skipping.

## Option B — Windows Task Scheduler (local fallback)

Runs the skill headless on this PC. Requires the PC powered on at 7:00 PM and the Claude
Code CLI + connectors authenticated for the local user.

```powershell
$action  = New-ScheduledTaskAction -Execute "claude" `
  -Argument '-p "/slack-digest past24h — generate and email the owner for approval, then stop at PENDING_APPROVAL"' `
  -WorkingDirectory "D:\skills\.claude\skills\slack-digest"
$trigger = New-ScheduledTaskTrigger -Daily -At 7:00PM
Register-ScheduledTask -TaskName "SlackDigestDaily" -Action $action -Trigger $trigger `
  -Description "Daily Slack digest (generate + owner review only)"
```

Verify with `Get-ScheduledTask SlackDigestDaily`; remove with
`Unregister-ScheduledTask SlackDigestDaily`.

## Either way

- Distribution is never scheduled. Only `/slack-digest approve <ID>` distributes, and
  only in PRODUCTION mode.
- Keep `mode: TEST` until you have confirmed a scheduled run emails you correctly.
