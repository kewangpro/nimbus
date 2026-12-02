"""Shared sprint placement for new email tasks and AI Schedule."""
from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Iterable, Optional
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from app.crud import crud_issue
from app.core.feedback_learning import topic_schedule_constraint

SPRINT_WEEKDAYS = 10

# Placement reasons for audits / feedback context
REASON_PINNED_DEADLINE = "pinned_deadline"
REASON_PREFER_EARLY = "prefer_early"
REASON_LOAD_BALANCE = "load_balance"

# Keyword-anchored deadlines only — ignore bare newsletter/publication dates.
_DEADLINE_PATTERNS = [
    re.compile(
        r"(?:due|deadline|submit\s+by|needed\s+by|complete\s+by|deliver\s+by|by)"
        r"\s*:?\s*(?:on\s+|the\s+)?"
        r"(\d{4}-\d{2}-\d{2})",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:due|deadline|submit\s+by|needed\s+by|complete\s+by|deliver\s+by|by)"
        r"\s*:?\s*(?:on\s+|the\s+)?"
        r"([A-Za-z]{3,9}\s+\d{1,2}(?:,?\s*\d{4})?)",
        re.IGNORECASE,
    ),
]

# Time-sensitive content without an explicit "due by" — place early, don't pin
# bare calendar/publication dates as hard deadlines.
_TIME_SENSITIVE_RE = re.compile(
    r"\b("
    r"upcoming|earnings|expires?|expir(?:e|ing)|asap|"
    r"today|tomorrow|this\s+week|end\s+of\s+(?:day|week)|eod|eow|"
    r"reminder|rsvp|time[- ]sensitive"
    r")\b",
    re.IGNORECASE,
)

# Bare MM/DD or MM/DD/YYYY event dates (earnings calendars, release lists).
_EVENT_MDY_RE = re.compile(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b")

_MONTH_DAY_FORMATS = (
    "%B %d, %Y",
    "%B %d %Y",
    "%b %d, %Y",
    "%b %d %Y",
    "%B %d",
    "%b %d",
)


def zoneinfo_for_user(user: Any) -> ZoneInfo:
    try:
        return ZoneInfo(getattr(user, "timezone", None) or "UTC")
    except Exception:
        return ZoneInfo("UTC")


def next_weekdays(from_date: date, count: int) -> list[date]:
    days: list[date] = []
    current = from_date
    while len(days) < count:
        if current.weekday() < 5:
            days.append(current)
        current += timedelta(days=1)
    return days


def truncate_for_schedule(text: Optional[str], max_chars: int = 400) -> str:
    if not text:
        return ""
    cleaned = re.sub(r"\s+", " ", text).strip()
    if len(cleaned) <= max_chars:
        return cleaned
    return cleaned[: max_chars - 1].rstrip() + "…"


def parse_extracted_due_date(value: Any, tz: ZoneInfo) -> Optional[datetime]:
    if value is None:
        return None
    if isinstance(value, list):
        value = value[0] if value else None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=tz)
        return value
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text or text.lower() in ("null", "none"):
        return None
    for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            parsed = datetime.strptime(text, fmt)
            return parsed.replace(tzinfo=tz)
        except ValueError:
            continue
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=tz)
        return parsed
    except ValueError:
        return None


def _parse_month_day(raw: str, today: date) -> Optional[date]:
    text = " ".join(raw.split())
    for fmt in _MONTH_DAY_FORMATS:
        try:
            parsed = datetime.strptime(text, fmt)
            year = parsed.year if "%Y" in fmt else today.year
            candidate = date(year, parsed.month, parsed.day)
            if "%Y" not in fmt and candidate < today:
                candidate = date(year + 1, parsed.month, parsed.day)
            return candidate
        except ValueError:
            continue
    return None


_MONTH = (
    r"jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|"
    r"aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?"
)
_MENTIONED_DATE_RE = re.compile(
    rf"\b(?:(?:mon|tues|tue|wednes|wed|thurs|thur|thu|fri|sat|sun)(?:day)?\s*,?\s+)?"
    rf"({_MONTH})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s*(\d{{4}}))?\b",
    re.IGNORECASE,
)
_ISO_DATE_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_DEADLINE_CUE_RE = re.compile(
    r"\b(?:ends?|ending|through|thru|until|till|before|deadline|due|"
    r"expires?|expiring|expiration|valid|closes?|closing|by|offer|sale)\b",
    re.IGNORECASE,
)
_RANGE_START_RE = re.compile(r"\s*(?:to|through|until|till|-)\b", re.IGNORECASE)
_REL_DAYS_RE = re.compile(r"\b(?:next|within|in)\s+(\d{1,2})\s+days?\b", re.IGNORECASE)
_REL_HOURS_RE = re.compile(
    r"\b(\d{1,3})\s*-\s*hour\b|\b(?:within|in|next)\s+(\d{1,3})\s+hours?\b",
    re.IGNORECASE,
)


def _month_number(name: str) -> Optional[int]:
    key = name.lower()[:3]
    months = {
        "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
        "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
    }
    return months.get(key)


def _date_from_parts(
    month: int,
    day: int,
    year: Optional[int],
    today: date,
) -> Optional[date]:
    try:
        if year is None:
            candidate = date(today.year, month, day)
            if candidate < today:
                candidate = date(today.year + 1, month, day)
            return candidate
        return date(year, month, day)
    except ValueError:
        return None


def _cued(text: str, start: int) -> bool:
    window = text[max(0, start - 90):start]
    return _DEADLINE_CUE_RE.search(window) is not None or re.search(r"\bto\s+$", window, re.I) is not None


def extract_deadline_hint(text: Optional[str], today: date) -> Optional[date]:
    """Earliest date the text treats as a deadline.

    A date counts when deadline language sits just before it
    ("ends Friday, December 4", "through Jan 31, 2027", "submit by 2026-10-15")
    or the text gives a short relative window ("next 3 days", "72-hour").
    Bare publication dates and calendar lists are ignored. The start of a
    "from DATE to DATE" range is ignored so the end date is the constraint.
    """
    if not text:
        return None
    candidates: list[date] = []

    for pattern in _DEADLINE_PATTERNS:
        match = pattern.search(text)
        if not match:
            continue
        raw = match.group(1).strip()
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
            try:
                candidates.append(datetime.strptime(raw, "%Y-%m-%d").date())
            except ValueError:
                continue
            continue
        parsed = _parse_month_day(raw, today)
        if parsed:
            candidates.append(parsed)

    for match in _MENTIONED_DATE_RE.finditer(text):
        if _RANGE_START_RE.match(text[match.end():match.end() + 24]):
            continue
        if not _cued(text, match.start()):
            continue
        month = _month_number(match.group(1))
        if month is None:
            continue
        year = int(match.group(3)) if match.group(3) else None
        parsed = _date_from_parts(month, int(match.group(2)), year, today)
        if parsed:
            candidates.append(parsed)

    for match in _ISO_DATE_RE.finditer(text):
        if not _cued(text, match.start()):
            continue
        try:
            candidates.append(date(int(match.group(1)), int(match.group(2)), int(match.group(3))))
        except ValueError:
            continue

    for match in _REL_DAYS_RE.finditer(text):
        days = int(match.group(1))
        if 1 <= days <= 14:
            candidates.append(today + timedelta(days=days))

    for match in _REL_HOURS_RE.finditer(text):
        hours = int(match.group(1) or match.group(2))
        if 1 <= hours <= 24 * 14:
            candidates.append(today + timedelta(days=max(1, (hours + 23) // 24)))

    if not candidates:
        return None
    upcoming = [d for d in candidates if d >= today]
    if upcoming:
        return min(upcoming)
    recent = [d for d in candidates if d >= today - timedelta(days=14)]
    if recent:
        return max(recent)
    return None


def _parse_event_mdy(month: int, day: int, year: Optional[int], today: date) -> Optional[date]:
    try:
        if year is None:
            candidate = date(today.year, month, day)
            # Yearless dates more than ~1 month in the past likely belong to the next year
            # only when they are far ahead; for earnings lists, past/near dates mean ASAP.
            return candidate
        if year < 100:
            year += 2000
        return date(year, month, day)
    except ValueError:
        return None


def content_prefers_early(text: Optional[str], today: date) -> bool:
    """
    True when content is time-sensitive but has no keyword deadline to pin.
    Examples: upcoming earnings calendars, reminders, ASAP asks.
    """
    if not text:
        return False
    if _TIME_SENSITIVE_RE.search(text):
        return True
    # Event dates at or before the end of this week → review soon, not day 10.
    week_end = today + timedelta(days=(4 - today.weekday()) % 7)
    for match in _EVENT_MDY_RE.finditer(text):
        month = int(match.group(1))
        day = int(match.group(2))
        year_raw = match.group(3)
        year = int(year_raw) if year_raw else None
        event = _parse_event_mdy(month, day, year, today)
        if event is None:
            continue
        if event <= week_end:
            return True
    return False


def day_number_for_deadline(
    deadline: date,
    weekday_dates: list[date],
) -> Optional[str]:
    """Map a deadline to a 1-based day bucket (exact or last weekday on/before)."""
    if not weekday_dates:
        return None
    if deadline < weekday_dates[0] or deadline > weekday_dates[-1]:
        return None
    for i, d in enumerate(weekday_dates):
        if d == deadline:
            return str(i + 1)
    for i in range(len(weekday_dates) - 1, -1, -1):
        if weekday_dates[i] <= deadline:
            return str(i + 1)
    return None


def snap_deadline_to_sprint_weekday(
    deadline: Optional[date],
    weekdays: list[date],
) -> Optional[date]:
    if deadline is None or not weekdays:
        return None
    pinned = day_number_for_deadline(deadline, weekdays)
    if not pinned:
        return None
    return weekdays[int(pinned) - 1]


def resolve_placement_deadline(
    *,
    today: date,
    weekdays: list[date],
    tz: ZoneInfo,
    content_text: Optional[str] = None,
    extracted_due: Any = None,
) -> Optional[date]:
    """
    Shared deadline resolution for email create and AI Schedule.
    Prefer keyword-anchored dates in content; else LLM/extracted due date.
    """
    hint = extract_deadline_hint(content_text, today)
    if hint is not None:
        snapped = snap_deadline_to_sprint_weekday(hint, weekdays)
        return snapped or hint

    parsed = parse_extracted_due_date(extracted_due, tz)
    if parsed is None:
        return None
    due = parsed.astimezone(tz).date()
    snapped = snap_deadline_to_sprint_weekday(due, weekdays)
    return snapped or due


def choose_sprint_due_date(
    extracted: Optional[date],
    today: date,
    weekdays: list[date],
    load_by_day: dict[date, int],
    *,
    prefer_early: bool = False,
    prefer_late: bool = False,
    pool_size: Optional[int] = None,
) -> date:
    """Keep in-sprint deadlines; otherwise place on the lightest weekday."""
    sprint_end = weekdays[-1]
    if extracted is not None and today <= extracted <= sprint_end:
        snapped = snap_deadline_to_sprint_weekday(extracted, weekdays)
        return snapped or extracted
    if prefer_early:
        pool = weekdays[:2]
    elif prefer_late and len(weekdays) > 2:
        pool = weekdays[2:]
    else:
        size = pool_size if pool_size is not None else len(weekdays)
        pool = weekdays[: max(1, min(size, len(weekdays)))]
    min_load = min(load_by_day.get(day, 0) for day in pool)
    for day in pool:
        if load_by_day.get(day, 0) == min_load:
            return day
    return weekdays[0]


def place_on_sprint_with_reason(
    *,
    today: date,
    weekdays: list[date],
    load_by_day: dict[date, int],
    tz: ZoneInfo,
    priority: Any = None,
    content_text: Optional[str] = None,
    extracted_due: Any = None,
    preferences: Optional[dict] = None,
) -> tuple[date, str]:
    """Single placement path used by email create and AI Schedule."""
    deadline = resolve_placement_deadline(
        today=today,
        weekdays=weekdays,
        tz=tz,
        content_text=content_text,
        extracted_due=extracted_due,
    )
    sprint_end = weekdays[-1]
    # A date inside the sprint is pinned. A date that just passed (within two
    # weeks) means this task is already late, so place it as soon as possible.
    # Older dates, including a stale extracted due date, are ignored.
    elapsed = False
    if deadline is not None and deadline < today:
        elapsed = deadline >= today - timedelta(days=14)
        deadline = None
    elif deadline is not None and deadline > sprint_end:
        deadline = None

    topic = topic_schedule_constraint(preferences, content_text)
    prefer_early = elapsed or str(priority or "").lower() in ("urgent", "high")
    if not prefer_early and deadline is None:
        prefer_early = content_prefers_early(content_text, today)
    if not prefer_early and deadline is None and topic and topic.prefer_early:
        prefer_early = True
    prefer_late = (
        deadline is None
        and not prefer_early
        and topic is not None
        and topic.prefer_late
    )

    chosen = choose_sprint_due_date(
        deadline,
        today,
        weekdays,
        load_by_day,
        prefer_early=prefer_early,
        prefer_late=prefer_late,
    )

    sprint_end = weekdays[-1]
    if deadline is not None and today <= deadline <= sprint_end:
        reason = REASON_PINNED_DEADLINE
    elif prefer_early:
        reason = REASON_PREFER_EARLY
    else:
        reason = REASON_LOAD_BALANCE
    return chosen, reason


def place_on_sprint(
    *,
    today: date,
    weekdays: list[date],
    load_by_day: dict[date, int],
    tz: ZoneInfo,
    priority: Any = None,
    content_text: Optional[str] = None,
    extracted_due: Any = None,
    preferences: Optional[dict] = None,
) -> date:
    """Single placement path used by email create and AI Schedule."""
    chosen, _ = place_on_sprint_with_reason(
        today=today,
        weekdays=weekdays,
        load_by_day=load_by_day,
        tz=tz,
        priority=priority,
        content_text=content_text,
        extracted_due=extracted_due,
        preferences=preferences,
    )
    return chosen


async def weekday_loads(
    db: AsyncSession,
    user: Any,
    weekdays: list[date],
    tz: ZoneInfo,
    *,
    exclude_issue_ids: Optional[Iterable[UUID]] = None,
) -> dict[date, int]:
    counts = {day: 0 for day in weekdays}
    exclude = set(exclude_issue_ids or [])
    issues = await crud_issue.get_multi(db, assignee_id=user.id, skip=0, limit=500)
    open_statuses = {"todo", "in_progress"}
    for issue in issues:
        if issue.id in exclude:
            continue
        if issue.status not in open_statuses:
            continue
        if issue.due_date is None:
            continue
        due_dt = issue.due_date
        if due_dt.tzinfo is None:
            due_dt = due_dt.replace(tzinfo=timezone.utc)
        due_day = due_dt.astimezone(tz).date()
        if due_day in counts:
            counts[due_day] += 1
    return counts


async def resolve_task_due_date_with_reason(
    db: AsyncSession,
    user: Any,
    *,
    priority: Any = None,
    content_text: Optional[str] = None,
    extracted_due: Any = None,
    now: Optional[datetime] = None,
    load_by_day: Optional[dict[date, int]] = None,
    exclude_issue_ids: Optional[Iterable[UUID]] = None,
) -> tuple[datetime, str]:
    """
    Shared due-date resolver for new email tasks and AI Schedule.
    Returns (due_datetime, placement_reason).
    """
    tz = zoneinfo_for_user(user)
    now_local = now.astimezone(tz) if now else datetime.now(tz)
    today = now_local.date()
    weekdays = next_weekdays(today, SPRINT_WEEKDAYS)
    loads = load_by_day if load_by_day is not None else await weekday_loads(
        db, user, weekdays, tz, exclude_issue_ids=exclude_issue_ids
    )
    preferences = getattr(user, "preferences", None) or {}
    chosen, reason = place_on_sprint_with_reason(
        today=today,
        weekdays=weekdays,
        load_by_day=loads,
        tz=tz,
        priority=priority,
        content_text=content_text,
        extracted_due=extracted_due,
        preferences=preferences,
    )
    return datetime.combine(chosen, time.min, tzinfo=tz), reason


async def resolve_task_due_date(
    db: AsyncSession,
    user: Any,
    *,
    priority: Any = None,
    content_text: Optional[str] = None,
    extracted_due: Any = None,
    now: Optional[datetime] = None,
    load_by_day: Optional[dict[date, int]] = None,
    exclude_issue_ids: Optional[Iterable[UUID]] = None,
) -> datetime:
    """
    Shared due-date resolver for new email tasks and AI Schedule.
    """
    due, _ = await resolve_task_due_date_with_reason(
        db,
        user,
        priority=priority,
        content_text=content_text,
        extracted_due=extracted_due,
        now=now,
        load_by_day=load_by_day,
        exclude_issue_ids=exclude_issue_ids,
    )
    return due


# Backward-compatible alias used by email paths / older tests
async def resolve_email_task_due_date(
    db: AsyncSession,
    user: Any,
    extracted_due: Any = None,
    priority: Any = None,
    now: Optional[datetime] = None,
    content_text: Optional[str] = None,
) -> datetime:
    return await resolve_task_due_date(
        db,
        user,
        priority=priority,
        content_text=content_text,
        extracted_due=extracted_due,
        now=now,
    )
