# Gmail access setup

Email is sent through the **claude.ai Gmail connector** (MCP). Authorization is OAuth
handled by Claude — no password, app password, or SMTP secret is stored in this repo.

## Enable it

1. In Claude, open **Connectors / Integrations** and connect **Gmail**. Authorize the
   account that should send the digests (here, `dilip.nakum@trivediinfotech.com`).
2. Grant send permission. Sending uses your own mailbox, so the owner review and team
   distribution emails come **from you**.
3. Confirm it is live: `list_labels` returns your labels (the `SENT` label exists).

## What the skill sends

- **Owner review** (every run, incl. TEST): one email to the owner with the PDF
  attached, marked PENDING_APPROVAL, with approve/reject instructions.
- **Team distribution** (PRODUCTION, post-approval only): one **individual** email per
  enabled recipient with the PDF attached. Recipients are never placed in a shared
  To/CC, so addresses are not exposed to each other.

Attachments are sent inline as base64 (`send_message` supports up to 25 MB combined).
Digest PDFs are small (text only), well under the limit.

## Validation & safety

- Recipient addresses are validated by `scripts/validate_recipients.py`; invalid or
  placeholder addresses are skipped and logged.
- Delivery results (sent / failed, with Gmail message id or error) are recorded per
  recipient in `state/digest.db` and `logs/audit.jsonl`.
- The skill confirms recipients with you before the first send and never sends to team
  members without an approved report in PRODUCTION mode.

If sends fail with auth errors, reconnect the Gmail connector and re-authorize the
sending account.
