import pytest

from validate_recipients import is_valid_email, validate_list, normalize_email


@pytest.mark.parametrize("addr", [
    "a@b.com", "dilip.nakum@trivediinfotech.com", "x+tag@sub.domain.co",
])
def test_valid(addr):
    assert is_valid_email(addr)


@pytest.mark.parametrize("addr", [
    "", None, "ADD_EMAIL_HERE", "no-at-sign", "two@@x.com", "a@b", "a b@c.com",
    "a@.com", "@b.com", "trailing@dot.", "a..b@c.com",
])
def test_invalid(addr):
    assert not is_valid_email(addr)


def test_validate_list_splits():
    valid, invalid = validate_list(["Good@X.com", "bad", "ADD_EMAIL_HERE"])
    assert valid == ["good@x.com"]
    assert invalid == ["bad", "ADD_EMAIL_HERE"]


def test_normalize():
    assert normalize_email("  Foo@Bar.COM ") == "foo@bar.com"
