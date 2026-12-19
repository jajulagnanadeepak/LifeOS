"""Expands calendar events (including recurring ones) into concrete occurrences.

Timed recurring events repeat at the same wall-clock time in the event's own time zone,
so a weekly 09:00 meeting stays at 09:00 after a daylight-saving change.
"""

import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.models import CalendarEvent, Task
from app.schemas.calendar import CalendarItem
from app.utils.recurrence import Rule, occurrences
from app.utils.time import user_zone

MAX_RANGE_DAYS = 400


@dataclass(frozen=True)
class Occurrence:
    event: CalendarEvent
    day: date
    start: datetime | None  # timed (UTC)
    end: datetime | None
    start_date: date | None  # all-day
    end_date: date | None


def expand(event: CalendarEvent, range_start: datetime, range_end: datetime, user_tz: str) -> Iterator[Occurrence]:
    rule = Rule.from_json(event.recurrence)
    excluded = set(event.excluded_dates or [])
    if event.all_day:
        assert event.start_date and event.end_date
        zone = user_zone(user_tz)
        r0, r1 = range_start.astimezone(zone).date(), range_end.astimezone(zone).date()
        span = event.end_date - event.start_date
        days = occurrences(rule, event.start_date, start=r0 - span, end=r1) if rule else iter([event.start_date])
        for d in days:
            if d.isoformat() in excluded:
                continue
            e = d + span
            if d <= r1 and e >= r0:
                yield Occurrence(event, d, None, None, d, e)
        return
    assert event.start_at and event.end_at
    zone = user_zone(event.timezone)
    local_start = event.start_at.astimezone(zone)
    duration = event.end_at - event.start_at
    if not rule:
        if event.start_at < range_end and event.end_at > range_start and local_start.date().isoformat() not in excluded:
            yield Occurrence(event, local_start.date(), event.start_at, event.end_at, None, None)
        return
    wall = time(local_start.hour, local_start.minute, local_start.second)
    first = (range_start - duration).astimezone(zone).date() - timedelta(days=1)
    last = range_end.astimezone(zone).date()
    for d in occurrences(rule, local_start.date(), start=first, end=last):
        if d.isoformat() in excluded:
            continue
        s = datetime.combine(d, wall, tzinfo=zone).astimezone(UTC)
        e = s + duration
        if s < range_end and e > range_start:
            yield Occurrence(event, d, s, e, None, None)


def events_in_range(db: Session, user_id: uuid.UUID, start: datetime, end: datetime, user_tz: str) -> list[Occurrence]:
    zone = user_zone(user_tz)
    d0 = start.astimezone(zone).date() - timedelta(days=1)
    d1 = end.astimezone(zone).date() + timedelta(days=1)
    rows = db.scalars(
        select(CalendarEvent).where(
            CalendarEvent.user_id == user_id,
            or_(
                and_(CalendarEvent.recurrence.is_(None), CalendarEvent.start_at < end, CalendarEvent.end_at > start),
                and_(CalendarEvent.recurrence.is_(None), CalendarEvent.start_date <= d1, CalendarEvent.end_date >= d0),
                and_(
                    CalendarEvent.recurrence.is_not(None),
                    or_(CalendarEvent.start_at < end, CalendarEvent.start_date <= d1),
                ),
            ),
        )
    ).all()
    out: list[Occurrence] = []
    for ev in rows:
        out.extend(expand(ev, start, end, user_tz))
    out.sort(key=lambda o: o.start or datetime.combine(o.start_date or o.day, time.min, tzinfo=zone))
    return out


def to_item(o: Occurrence) -> CalendarItem:
    ev = o.event
    if ev.all_day:
        assert o.start_date and o.end_date
        start, end = o.start_date.isoformat(), o.end_date.isoformat()
    else:
        assert o.start and o.end
        start, end = o.start.isoformat(), o.end.isoformat()
    return CalendarItem(
        id=f"{ev.id}:{o.day.isoformat()}",
        type="event",
        source_id=ev.id,
        title=ev.title,
        all_day=ev.all_day,
        start=start,
        end=end,
        occurrence_date=o.day,
        is_recurring=ev.recurrence is not None,
        color=ev.color,
        location=ev.location,
        description=ev.description,
        task_id=ev.task_id,
    )


def task_items(db: Session, user_id: uuid.UUID, start: datetime, end: datetime, user_tz: str) -> list[CalendarItem]:
    zone = user_zone(user_tz)
    d0, d1 = start.astimezone(zone).date(), end.astimezone(zone).date()
    rows = db.scalars(
        select(Task).where(
            Task.user_id == user_id,
            Task.due_date >= d0,
            Task.due_date <= d1,
            Task.status != "archived",
        )
    ).all()
    items = []
    for t in rows:
        assert t.due_date
        if t.due_time:
            s = datetime.combine(t.due_date, t.due_time, tzinfo=zone).astimezone(UTC)
            start_s, end_s, all_day = s.isoformat(), (s + timedelta(minutes=30)).isoformat(), False
        else:
            start_s = end_s = t.due_date.isoformat()
            all_day = True
        items.append(
            CalendarItem(
                id=f"task:{t.id}",
                type="task",
                source_id=t.id,
                title=t.title,
                all_day=all_day,
                start=start_s,
                end=end_s,
                occurrence_date=t.due_date,
                task_id=t.id,
                completed=t.status == "completed",
            )
        )
    return items


def occurrence_start_utc(o: Occurrence) -> datetime:
    if o.start is not None:
        return o.start
    zone = user_zone(o.event.timezone)
    return datetime.combine(o.start_date or o.day, time.min, tzinfo=zone).astimezone(UTC)
