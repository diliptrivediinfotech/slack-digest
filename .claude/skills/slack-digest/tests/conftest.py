import json
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))


def _write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


@pytest.fixture
def home(tmp_path, monkeypatch):
    """Isolated SLACK_DIGEST_HOME with minimal config; returns the root path."""
    monkeypatch.setenv("SLACK_DIGEST_HOME", str(tmp_path))
    monkeypatch.delenv("SLACK_DIGEST_MODE", raising=False)
    _write(tmp_path / "config" / "settings.json", {
        "mode": "TEST", "timezone": "Asia/Kolkata", "approval_expiry_hours": 72,
        "email": {}, "pdf": {"org_name": "Test Org", "title": "Digest"},
    })
    _write(tmp_path / "config" / "team-members.json", {
        "owner": {"name": "Dilip", "email": "dilip.nakum@trivediinfotech.com"},
        "team_members": [
            {"name": "Enabled One", "email": "one@example.com", "enabled": True},
            {"name": "Disabled Two", "email": "two@example.com", "enabled": False},
            {"name": "Placeholder", "email": "ADD_EMAIL_HERE", "enabled": True},
        ],
    })
    return tmp_path
