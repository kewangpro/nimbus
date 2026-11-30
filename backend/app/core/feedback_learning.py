"""Aggregate task feedback into per-user preferences for scheduling/triage."""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.crud import crud_feedback, crud_user
from app.models.user import User

_WORD_RE = re.compile(r"[a-z0-9]{3,}")


def _title_keywords(title: Optional[str], limit: int = 6) -> List[str]:
    if not title:
        return []
    words = _WORD_RE.findall(title.lower())
    stop = {
        "the", "and", "for", "with", "from", "this", "that", "your", "you",
        "inc", "ltd", "plc", "auto", "task",
    }
    out: List[str] = []
    for w in words:
        if w in stop or w in out:
            continue
        out.append(w)
        if len(out) >= limit:
            break
    return out


def build_preferences_from_feedback(rows: List[Any]) -> Dict[str, Any]:
    """Derive schedule/priority preference hints from recent feedback rows."""
    if not rows:
        return {}

    total = len(rows)
    too_late = sum(1 for r in rows if r.schedule_rating == "too_late")
    too_early = sum(1 for r in rows if r.schedule_rating == "too_early")
    too_high = sum(1 for r in rows if r.priority_rating == "too_high")
    too_low = sum(1 for r in rows if r.priority_rating == "too_low")
    email_rows = [
        r for r in rows
        if (r.context or {}).get("source") in ("email", "manual", "bulk")
    ]
    email_too_high = sum(1 for r in email_rows if r.priority_rating == "too_high")

    keyword_counts: Dict[str, int] = {}
    for r in rows:
        if r.schedule_rating != "too_late":
            continue
        title = (r.context or {}).get("title") or ""
        for kw in _title_keywords(title):
            keyword_counts[kw] = keyword_counts.get(kw, 0) + 1

    prefer_early_keywords = [
        kw for kw, _ in sorted(keyword_counts.items(), key=lambda x: (-x[1], x[0]))[:12]
    ]
    # Seed known time-sensitive tokens so sparse feedback still helps.
    for seed in ("upcoming", "earnings", "reminder", "asap"):
        if seed not in prefer_early_keywords:
            prefer_early_keywords.append(seed)

    examples: List[Dict[str, Any]] = []
    for r in rows[:8]:
        ctx = r.context or {}
        if r.schedule_rating == "unset" and r.priority_rating == "unset":
            continue
        examples.append({
            "title": (ctx.get("title") or "")[:120],
            "priority": ctx.get("priority"),
            "due_date": ctx.get("due_date"),
            "source": ctx.get("source"),
            "schedule_rating": r.schedule_rating,
            "priority_rating": r.priority_rating,
        })

    email_default_shift = 0
    if email_rows:
        ratio = email_too_high / max(len(email_rows), 1)
        if ratio >= 0.4:
            email_default_shift = -1  # bias toward lower priority

    return {
        "schedule": {
            "late_bias": round(too_late / total, 3),
            "early_bias": round(too_early / total, 3),
            "prefer_early_keywords": prefer_early_keywords[:16],
            "shrink_pool": too_late / total >= 0.35,
        },
        "priority": {
            "too_high_rate": round(too_high / total, 3),
            "too_low_rate": round(too_low / total, 3),
            "email_default_shift": email_default_shift,
        },
        "examples": examples[:5],
        "feedback_count": total,
    }


async def recompute_user_preferences(db: AsyncSession, user: User) -> Dict[str, Any]:
    rows = await crud_feedback.list_for_user(db, user_id=user.id, limit=40)
    prefs = build_preferences_from_feedback(rows)
    await crud_user.update(db, db_obj=user, obj_in={"preferences": prefs})
    return prefs


def few_shot_prompt_block(preferences: Optional[Dict[str, Any]]) -> str:
    if not preferences:
        return ""
    examples = preferences.get("examples") or []
    if not examples:
        return ""
    lines = ["User feedback on past similar tasks (respect these preferences):"]
    for ex in examples[:5]:
        bits = []
        if ex.get("schedule_rating") and ex["schedule_rating"] != "unset":
            bits.append(f"schedule={ex['schedule_rating']}")
        if ex.get("priority_rating") and ex["priority_rating"] != "unset":
            bits.append(f"priority={ex['priority_rating']}")
        if not bits:
            continue
        title = ex.get("title") or "(untitled)"
        lines.append(f"- \"{title}\": " + ", ".join(bits))
    if len(lines) == 1:
        return ""
    return "\n".join(lines)


def user_prefers_early_for_content(
    preferences: Optional[Dict[str, Any]],
    content_text: Optional[str],
) -> bool:
    if not preferences:
        return False
    schedule = preferences.get("schedule") or {}
    late_bias = float(schedule.get("late_bias") or 0)
    keywords = schedule.get("prefer_early_keywords") or []
    text = (content_text or "").lower()
    if late_bias >= 0.35 and any(kw in text for kw in keywords):
        return True
    if late_bias >= 0.5:
        return True
    return False


def sprint_pool_size(preferences: Optional[Dict[str, Any]], default: int = 10) -> int:
    if not preferences:
        return default
    schedule = preferences.get("schedule") or {}
    if schedule.get("shrink_pool"):
        return min(5, default)
    return default
