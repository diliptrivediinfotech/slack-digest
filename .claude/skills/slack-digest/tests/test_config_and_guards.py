import pytest

import config_loader
from config_loader import ConfigError


def test_enabled_recipients_filters_disabled_and_placeholder(home):
    rec = config_loader.enabled_recipients()
    assert [r["email"] for r in rec] == ["one@example.com"]


def test_skipped_recipients_reports_reasons(home):
    skipped = {s["name"]: s["reason"] for s in config_loader.skipped_recipients()}
    assert skipped["Disabled Two"] == "disabled"
    assert skipped["Placeholder"] == "placeholder email"


def test_assert_owner_accepts_owner(home):
    assert config_loader.assert_owner("Dilip.Nakum@trivediinfotech.com") == \
        "dilip.nakum@trivediinfotech.com"


def test_assert_owner_rejects_other(home):
    with pytest.raises(ConfigError):
        config_loader.assert_owner("someone.else@evil.com")


def test_guard_distribution_blocks_test_mode():
    with pytest.raises(ConfigError):
        config_loader.guard_distribution_mode("TEST")
    config_loader.guard_distribution_mode("PRODUCTION")  # no raise


def test_mode_env_override(home, monkeypatch):
    assert config_loader.get_mode() == "TEST"
    monkeypatch.setenv("SLACK_DIGEST_MODE", "production")
    assert config_loader.get_mode() == "PRODUCTION"


def test_mode_rejects_garbage(home, monkeypatch):
    monkeypatch.setenv("SLACK_DIGEST_MODE", "banana")
    with pytest.raises(ConfigError):
        config_loader.get_mode()
