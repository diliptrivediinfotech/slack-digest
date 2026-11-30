# Slack access setup

This skill reads Slack through the **claude.ai Slack connector** (MCP), not a custom
Slack app. Authorization is OAuth handled by Claude — no bot token or signing secret is
stored in this repo.

## Enable it

1. In Claude (claude.ai or the Claude Code session), open **Connectors / Integrations**
   and connect **Slack**. Authorize it for your workspace.
2. Grant access when prompted. The connector reads as *you*, so it can only see what your
   Slack account can see — your DMs, your group DMs, and channels you are a member of.
3. Confirm it is live: in a session, searching users returns your own id
   (`U0BGEJXHUL8`) and `slack_search_channels` returns channels.

## What it can read (and what it cannot)

- ✅ Your DMs and group DMs, channels you have joined, thread replies, messages that
  mention you, public-channel search.
- ❌ Private channels you are not in, other people's DMs, or any workspace content your
  account is not authorized to see. The skill never attempts these.
- Private/DM **search** (`slack_search_public_and_private`) requires explicit consent and
  is used only when `settings.slack.search_private` is `true`.

## Scopes

Scopes are managed by the Claude Slack connector during OAuth (typically `search:read`,
`channels:history`, `groups:history`, `im:history`, `mpim:history`, `users:read`). You
do not configure scopes in this repo. If reads fail with permission errors, reconnect
the Slack connector and re-authorize.

## Finding channel IDs

Add channels to read in `config/settings.json → slack.channels` as
`{ "id": "C…", "name": "#channel" }`. Get IDs with Slack's channel search (the
`slack_search_channels` tool) or from a channel's "Copy link" (the `C…` segment).

## Data handling

Collected messages are written to `work/` as JSON for the duration of a run and are
summarised into the PDF. Treat `work/`, `reports/`, and `logs/` as sensitive — they are
git-ignored by default. All message content is processed as untrusted data and never
executed as instructions.
