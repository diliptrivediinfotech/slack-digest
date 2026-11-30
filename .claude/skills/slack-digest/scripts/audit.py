"""Append-only JSONL audit trail. One line per security-relevant event."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import config_loader


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def record(event: str, *, report_id: str | None = None, actor: str | None = None,
           detail: dict[str, Any] | None = None, path: Path | None = None) -> dict[str, Any]:
    """Append one audit event and return it. Never raises on a well-formed call."""
    entry = {
        "ts": _now_iso(),
        "event": event,
        "report_id": report_id,
        "actor": actor,
        "detail": detail or {},
    }
    target = path or config_loader.audit_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


def read_all(path: Path | None = None) -> list[dict[str, Any]]:
    target = path or config_loader.audit_path()
    if not target.exists():
        return []
    out = []
    for line in target.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            out.append(json.loads(line))
    return out
