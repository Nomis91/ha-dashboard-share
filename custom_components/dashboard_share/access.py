"""Account rules, password hashing and short-lived guest sessions."""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import time
from collections import Counter, defaultdict, deque
from datetime import date, datetime, timedelta


class Denied(Exception):
    """Expected, safe-to-display request failure."""

    def __init__(self, message="forbidden", status=403):
        super().__init__(message)
        self.status = status


def check(valid, message="invalid_input", status=400):
    if not valid:
        raise Denied(message, status)


def string(value, limit=100):
    check(isinstance(value, str) and len(value) <= limit)
    return value


def password_hash(password, salt=None):
    """Run only in an executor. scrypt, 32 MiB per computation."""
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(
        password.encode(),
        salt=bytes.fromhex(salt),
        n=2**15,
        r=8,
        p=3,
        maxmem=64 * 1024**2,
        dklen=32,
    )
    return {"salt": salt, "digest": digest.hex()}


def validate_rules(data):
    user = string(data.get("username"), 48).strip().lower()
    check(
        re.fullmatch(r"[a-z0-9][a-z0-9._-]{1,47}", user),
        "invalid_username",
    )
    active = data.get("active")
    check(type(active) is bool)
    minutes = data.get("minutes")
    permanent = data.get("permanent", False)
    check(type(permanent) is bool, "invalid_duration")
    check(
        type(minutes) is int and 1 <= minutes <= 1440,
        "invalid_duration",
    )
    days = data.get("days")
    check(
        isinstance(days, list)
        and 1 <= len(days) <= 7
        and all(type(d) is int and 0 <= d <= 6 for d in days)
        and len(set(days)) == len(days),
        "invalid_weekdays",
    )
    first, last = (string(data.get(k)) for k in ("first", "last"))
    for value in (first, last):
        if value:
            try:
                check(date.fromisoformat(value).isoformat() == value)
            except ValueError as err:
                raise Denied("invalid_date", 400) from err
    check(not last or first <= last, "invalid_range")
    start, end = (string(data.get(k)) for k in ("start", "end"))
    if start or end:
        check(
            start != end
            and all(
                re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", x, re.ASCII)
                for x in (start, end)
            ),
            "invalid_window",
        )
    return {
        "username": user,
        "active": active,
        "minutes": minutes,
        "permanent": permanent,
        "days": days,
        "first": first,
        "last": last,
        "start": start,
        "end": end,
    }


def window(account, now: datetime):
    """Return the permitted window's start date, or None. Dates bound actual access."""
    today = now.date()
    if (
        not account["active"]
        or today.isoformat() < account["first"]
        or (account["last"] and today.isoformat() > account["last"])
    ):
        return None
    clock = now.strftime("%H:%M")
    start, end = account["start"], account["end"]
    if start and start < end and not start <= clock < end:
        return None
    if start > end:
        if end <= clock < start:
            return None
        if clock < end:
            today -= timedelta(days=1)
    if today.weekday() not in account["days"] or today.isoformat() < account["first"]:
        return None
    return today if start else True


class Sessions:
    """Process-local tokens only. Apply limits before scheduling expensive work."""

    def __init__(self):
        self.tokens = {}
        self.attempts = defaultdict(deque)
        self.dummy = {"salt": secrets.token_hex(16), "digest": "0" * 64}

    def throttle(self, remote):
        now = time.monotonic()
        for key, times in list(self.attempts.items()):
            while times and times[0] <= now - 60:
                times.popleft()
            if not times:
                del self.attempts[key]
        for key, limit in ((None, 40), (remote or "unknown", 6)):
            check(
                len(self.attempts.get(key, ())) < limit,
                "too_many",
                429,
            )
        self.attempts[None].append(now)
        self.attempts[remote or "unknown"].append(now)

    def issue(self, account, now, digest):
        allowed = window(account, now) if account else None
        expected = account["password"] if account else self.dummy
        check(
            hmac.compare_digest(expected["digest"], digest["digest"]) and allowed,
            "login_failed",
            403,
        )
        stamp = time.monotonic()
        self.tokens = {
            k: v for k, v in self.tokens.items() if v[1] is None or v[1] > stamp
        }
        token = secrets.token_urlsafe(32)
        self.tokens[token] = (
            account["username"],
            None
            if account.get("permanent") is True
            else stamp + account["minutes"] * 60,
            allowed,
        )
        return token

    def authorize(self, token, accounts, now):
        name, deadline, allowed = self.tokens.get(token, ("", 0, None))
        account = accounts.get(name)
        if (
            not account
            or (deadline is not None and deadline <= time.monotonic())
            or window(account, now) != allowed
        ):
            self.tokens.pop(token, None)
            raise Denied("expired", 403)
        return account

    def counts(self, accounts, now):
        """Return a snapshot of valid sessions without exposing session IDs."""
        counts = Counter()
        for token in list(self.tokens):
            try:
                account = self.authorize(token, accounts, now)
            except Denied:
                continue
            counts[account["username"]] += 1
        return counts

    def revoke(self, name):
        self.tokens = {k: v for k, v in self.tokens.items() if v[0] != name}
