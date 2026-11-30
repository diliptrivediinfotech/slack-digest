"""Configuration, path resolution, and policy guards for the slack-digest skill.

Everything that needs to know "where is the data", "what mode are we in", or
"who is the owner" goes through here, so the policy lives in exactly one place.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from validate_recipients import is_valid_email, PLACEHOLDER_TOKENS


class ConfigError(Exception):
    """Raised when configuration is missing, malformed, or fails a policy check."""


# Skill package root = parent of this scripts/ directory, overridable for tests.
def skill_home() -> Path:
    env = os.environ.get("SLACK_DIGEST_HOME")
    if env:
        return Path(env).resolve()
    return Path(__file__).resolve().parent.parent


def _home() -> Path:
    return skill_home()


def config_dir() -> Path:
    return _home() / "config"


def state_dir() -> Path:
    return _home() / "state"


def logs_dir() -> Path:
    return _home() / "logs"


def work_dir() -> Path:
    return _home() / "work"


def reports_dir() -> Path:
    return _home() / "reports"


def templates_dir() -> Path:
    return _home() / "templates"


def db_path() -> Path:
    return state_dir() / "digest.db"


def audit_path() -> Path:
    return logs_dir() / "audit.jsonl"


def ensure_dirs() -> None:
    for d in (state_dir(), logs_dir(), work_dir(), reports_dir()):
        d.mkdir(parents=True, exist_ok=True)


def _load_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise ConfigError(f"Missing config file: {path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigError(f"Invalid JSON in {path}: {exc}") from exc


def load_settings() -> dict[str, Any]:
    return _load_json(config_dir() / "settings.json")


def load_team() -> dict[str, Any]:
    return _load_json(config_dir() / "team-members.json")


# --- Mode ------------------------------------------------------------------

VALID_MODES = ("TEST", "PRODUCTION")


def get_mode(settings: dict[str, Any] | None = None) -> str:
    """TEST or PRODUCTION. Env var SLACK_DIGEST_MODE overrides the file."""
    env = os.environ.get("SLACK_DIGEST_MODE")
    mode = (env or (settings or load_settings()).get("mode", "TEST")).upper()
    if mode not in VALID_MODES:
        raise ConfigError(f"mode must be one of {VALID_MODES}, got {mode!r}")
    return mode


def guard_distribution_mode(mode: str) -> None:
    """Block distribution entirely in TEST mode. Raises ConfigError if blocked."""
    if mode == "TEST":
        raise ConfigError(
            "Distribution is blocked in TEST mode. The owner review email is still "
            "sent, but team members never receive anything until mode=PRODUCTION."
        )


# --- Owner / recipients ----------------------------------------------------


def owner(team: dict[str, Any] | None = None) -> dict[str, str]:
    data = (team or load_team()).get("owner") or {}
    email = data.get("email", "")
    if not is_valid_email(email):
        raise ConfigError(f"owner.email is not a valid address: {email!r}")
    return {"name": data.get("name", "Owner"), "email": email.strip().lower()}


def owner_email(team: dict[str, Any] | None = None) -> str:
    return owner(team)["email"]


def assert_owner(actor: str, team: dict[str, Any] | None = None) -> str:
    """Approval/rejection identity gate. Returns normalized owner email or raises.

    Only the configured owner address may approve or reject a report. An actor
    string that does not match is rejected — this is what stops an email reply or
    Slack message from a different user ever counting as approval.
    """
    want = owner_email(team)
    got = (actor or "").strip().lower()
    if got != want:
        raise ConfigError(
            f"Approval/rejection must come from the owner ({want}). "
            f"Refusing actor {actor!r}."
        )
    return want


def enabled_recipients(team: dict[str, Any] | None = None) -> list[dict[str, str]]:
    """Team members that are enabled AND have a valid, non-placeholder email.

    Disabled members, placeholders (ADD_EMAIL_HERE), and invalid addresses are
    silently skipped so an un-configured recipient can never receive a report.
    """
    team = team or load_team()
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for m in team.get("team_members", []):
        if not m.get("enabled"):
            continue
        email = (m.get("email") or "").strip()
        if not email or email.upper() in PLACEHOLDER_TOKENS:
            continue
        if not is_valid_email(email):
            continue
        key = email.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append({"name": m.get("name", email), "email": key})
    return out


def skipped_recipients(team: dict[str, Any] | None = None) -> list[dict[str, str]]:
    """Members that exist in config but will NOT receive a report, with a reason."""
    team = team or load_team()
    out: list[dict[str, str]] = []
    for m in team.get("team_members", []):
        email = (m.get("email") or "").strip()
        name = m.get("name", email or "?")
        if not m.get("enabled"):
            reason = "disabled"
        elif not email or email.upper() in PLACEHOLDER_TOKENS:
            reason = "placeholder email"
        elif not is_valid_email(email):
            reason = "invalid email"
        else:
            continue
        out.append({"name": name, "email": email, "reason": reason})
    return out
