"""Aggregate task feedback into per-user preferences for scheduling/triage.

Every rating applies only to tasks that share a phrase with the rated task.
Dates are not learned here — the scheduler reads dates from the task text.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.crud import crud_feedback, crud_user
from app.models.user import User

_WORD_RE = re.compile(r"[a-z0-9]{3,}")
_LEVELS = ("low", "medium", "high", "urgent")

_STOP = {
    "the", "and", "for", "with", "from", "this", "that", "your", "you",
    "inc", "ltd", "plc", "auto", "task", "email", "update", "updates",
}


def _content_words(title: Optional[str]) -> List[str]:
    if not title:
        return []
    return [w for w in _WORD_RE.findall(title.lower()) if w not in _STOP]


def _phrases(title: Optional[str]) -> List[str]:
    """Distinctive 2-word phrases from a feedback title."""
    words = _content_words(title)
    phrases: List[str] = []
    for i in range(len(words) - 1):
        phrase = f"{words[i]} {words[i + 1]}"
        if phrase not in phrases:
            phrases.append(phrase)
    return phrases


def _matches(phrases: List[str], text: str) -> bool:
    return any(phrase and phrase in text for phrase in phrases)


def build_preferences_from_feedback(rows: List[Any]) -> Dict[str, Any]:
    """Derive per-task phrase rules from recent feedback rows."""
    if not rows:
        return {}

    by_title: Dict[str, Dict[str, Any]] = {}
    for r in rows:
        schedule = r.schedule_rating if r.schedule_rating in ("too_late", "too_early") else None
        priority = r.priority_rating if r.priority_rating in ("too_high", "too_low") else None
        if schedule is None and priority is None:
            continue
        title = (r.context or {}).get("title") or ""
        phrases = _phrases(title)
        if not phrases:
            continue
        key = title.strip().lower()[:120]
        existing = by_title.get(key)
        if existing is None:
            by_title[key] = {
                "phrases": phrases,
                "schedule": schedule,
                "priority": priority,
                "title": title[:120],
            }
            continue
        if schedule and not existing["schedule"]:
            existing["schedule"] = schedule
        if priority and not existing["priority"]:
            existing["priority"] = priority
    topic_rules = list(by_title.values())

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

    return {
        "schedule": {
            "topic_rules": topic_rules[:20],
        },
        "examples": examples[:5],
        "feedback_count": len(rows),
    }


async def recompute_user_preferences(db: AsyncSession, user: User) -> Dict[str, Any]:
    rows = await crud_feedback.list_for_user(db, user_id=user.id, limit=40)
    prefs = build_preferences_from_feedback(rows)
    await crud_user.update(db, db_obj=user, obj_in={"preferences": prefs})
    return prefs


def few_shot_prompt_block(
    preferences: Optional[Dict[str, Any]],
    content_text: Optional[str] = None,
) -> str:
    """Few-shots only for examples that share a phrase with this task."""
    if not preferences or not content_text:
        return ""
    examples = preferences.get("examples") or []
    if not examples:
        return ""
    text = content_text.lower()
    lines = ["User feedback on this kind of task (apply only because it matches):"]
    for ex in examples[:5]:
        title = ex.get("title") or ""
        if not _matches(_phrases(title), text):
            continue
        bits = []
        if ex.get("schedule_rating") and ex["schedule_rating"] != "unset":
            bits.append(f"schedule={ex['schedule_rating']}")
        if ex.get("priority_rating") and ex["priority_rating"] != "unset":
            bits.append(f"priority={ex['priority_rating']}")
        if not bits:
            continue
        lines.append(f"- \"{title or '(untitled)'}\": " + ", ".join(bits))
    if len(lines) == 1:
        return ""
    return "\n".join(lines)


@dataclass
class TopicConstraint:
    """Schedule/priority hint that applies only when content matches a rated task."""

    prefer_early: bool = False
    prefer_late: bool = False
    priority_shift: int = 0


def topic_schedule_constraint(
    preferences: Optional[Dict[str, Any]],
    content_text: Optional[str],
) -> Optional[TopicConstraint]:
    """Match feedback to similar tasks only. No global bias and no holiday list."""
    if not preferences or not content_text:
        return None
    rules = (preferences.get("schedule") or {}).get("topic_rules") or []
    text = content_text.lower()
    prefer_early = False
    prefer_late = False
    too_high = False
    too_low = False
    matched = False
    for rule in rules:
        if not _matches(rule.get("phrases") or [], text):
            continue
        matched = True
        schedule = rule.get("schedule")
        if schedule == "too_late":
            prefer_early = True
        elif schedule == "too_early":
            prefer_late = True
        priority = rule.get("priority")
        if priority == "too_high":
            too_high = True
        elif priority == "too_low":
            too_low = True
    if not matched:
        return None
    if prefer_early and prefer_late:
        prefer_early = False
        prefer_late = False
    shift = 0
    if too_high and not too_low:
        shift = -1
    elif too_low and not too_high:
        shift = 1
    return TopicConstraint(
        prefer_early=prefer_early,
        prefer_late=prefer_late,
        priority_shift=shift,
    )


def apply_topic_priority(
    preferences: Optional[Dict[str, Any]],
    content_text: Optional[str],
    priority: Any,
) -> str:
    """Lower or raise priority only when this text matches a rated task."""
    raw = str(priority or "medium").lower()
    if raw not in _LEVELS:
        raw = "medium"
    topic = topic_schedule_constraint(preferences, content_text)
    shift = topic.priority_shift if topic else 0
    if shift == 0:
        return raw
    idx = max(0, min(len(_LEVELS) - 1, _LEVELS.index(raw) + shift))
    return _LEVELS[idx]
