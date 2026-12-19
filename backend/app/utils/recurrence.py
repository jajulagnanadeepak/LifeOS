"""Recurrence rules shared by tasks, calendar events and automations.

A rule is stored as JSON: {"freq": "weekly", "interval": 1, "weekdays": [0, 2], "until": "2027-01-31"}.
`weekdays` uses Monday = 0. Monthly rules keep the anchor's day of month and clamp it to the
last day of shorter months (Jan 31 -> Feb 28 -> Mar 31), which is what people expect from
"every month on the 31st".
"""

from __future__ import annotations

import calendar
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from typing import Any, Literal
from zoneinfo import ZoneInfo

Freq = Literal["daily", "weekly", "monthly", "yearly"]
MAX_OCCURRENCES = 1000


@dataclass(frozen=True)
class Rule:
    freq: Freq
    interval: int = 1
    weekdays: tuple[int, ...] = field(default_factory=tuple)
    until: date | None = None

    @classmethod
    def from_json(cls, data: dict[str, Any] | None) -> Rule | None:
        if not data or not data.get("freq"):
            return None
        until = data.get("until")
        return cls(
            freq=data["freq"],
            interval=max(1, int(data.get("interval") or 1)),
            weekdays=tuple(sorted({int(d) for d in data.get("weekdays") or [] if 0 <= int(d) <= 6})),
            until=date.fromisoformat(until) if isinstance(until, str) and until else None,
        )


def add_months(d: date, months: int, day: int | None = None) -> date:
    """`d` moved by `months`, keeping `day` (default d.day) clamped to the month length."""
    total = d.year * 12 + (d.month - 1) + months
    year, month = divmod(total, 12)
    month += 1
    last = calendar.monthrange(year, month)[1]
    return date(year, month, min(day or d.day, last))


def occurrences(rule: Rule, anchor: date, *, start: date | None = None, end: date | None = None) -> Iterator[date]:
    """Dates of the series starting at `anchor` (inclusive), limited to [start, end]."""
    start = start or anchor
    produced = 0

    def ok(d: date) -> bool:
        return d >= anchor and (rule.until is None or d <= rule.until)

    def done(d: date) -> bool:
        return (end is not None and d > end) or (rule.until is not None and d > rule.until)

    if rule.freq == "daily":
        # Jump straight to the first occurrence on/after `start`.
        skip = max(0, (start - anchor).days)
        n = -(-skip // rule.interval)  # ceil division
        d = anchor + timedelta(days=n * rule.interval)
        while not done(d) and produced < MAX_OCCURRENCES:
            if ok(d):
                produced += 1
                yield d
            d += timedelta(days=rule.interval)
    elif rule.freq == "weekly":
        days = rule.weekdays or (anchor.weekday(),)
        week0 = anchor - timedelta(days=anchor.weekday())
        weeks_skip = max(0, (start - week0).days // 7)
        n = weeks_skip // rule.interval
        while produced < MAX_OCCURRENCES:
            week = week0 + timedelta(weeks=n * rule.interval)
            if done(week):
                return
            for wd in days:
                d = week + timedelta(days=wd)
                if done(d):
                    return
                if d >= start and ok(d):
                    produced += 1
                    yield d
            n += 1
    elif rule.freq in ("monthly", "yearly"):
        step = rule.interval * (12 if rule.freq == "yearly" else 1)
        months_skip = max(0, (start.year - anchor.year) * 12 + start.month - anchor.month - 1)
        n = months_skip // step
        while produced < MAX_OCCURRENCES:
            d = add_months(anchor, n * step, anchor.day)
            if done(d):
                return
            if d >= start and ok(d):
                produced += 1
                yield d
            n += 1


def next_after(rule: Rule, anchor: date, after: date) -> date | None:
    """First occurrence strictly after `after`."""
    for d in occurrences(rule, anchor, start=after + timedelta(days=1)):
        return d
    return None


def zoned_instant(day: date, wall: time, tz: str) -> datetime:
    """The UTC-aware instant for wall-clock `wall` on `day` in `tz` (DST-aware)."""
    from datetime import UTC

    return datetime.combine(day, wall, tzinfo=ZoneInfo(tz)).astimezone(UTC)
