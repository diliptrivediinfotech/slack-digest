"""Email address validation. Dependency-free (stdlib regex only)."""
from __future__ import annotations

import re

PLACEHOLDER_TOKENS = {"ADD_EMAIL_HERE", "CHANGE_ME", "TODO", "TBD"}

_EMAIL_RE = re.compile(
    r"^[A-Za-z0-9!#$%&'*+/=?^_`{|}~.-]+@[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)+$"
)


def is_valid_email(addr: str | None) -> bool:
    if not addr or not isinstance(addr, str):
        return False
    addr = addr.strip()
    if not addr or addr.upper() in PLACEHOLDER_TOKENS:
        return False
    if len(addr) > 254 or " " in addr or addr.count("@") != 1:
        return False
    local, _, _domain = addr.partition("@")
    if not local or len(local) > 64 or ".." in addr:
        return False
    return bool(_EMAIL_RE.match(addr))


def normalize_email(addr: str) -> str:
    return addr.strip().lower()


def validate_list(addrs) -> tuple[list[str], list[str]]:
    """Return (valid_normalized, invalid_raw)."""
    valid: list[str] = []
    invalid: list[str] = []
    for a in addrs:
        if is_valid_email(a):
            valid.append(normalize_email(a))
        else:
            invalid.append(a)
    return valid, invalid


if __name__ == "__main__":
    import sys

    for arg in sys.argv[1:]:
        print(f"{arg}\t{'valid' if is_valid_email(arg) else 'INVALID'}")
