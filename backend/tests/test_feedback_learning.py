from datetime import date
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from app.core.feedback_learning import (
    apply_topic_priority,
    build_preferences_from_feedback,
    few_shot_prompt_block,
    topic_schedule_constraint,
)
from app.core.scheduling import (
    SPRINT_WEEKDAYS,
    next_weekdays,
    place_on_sprint,
)


def _row(schedule, priority, title):
    return SimpleNamespace(
        schedule_rating=schedule,
        priority_rating=priority,
        context={"title": title, "source": "email"},
    )


def test_feedback_is_phrase_specific_not_a_global_bias():
    prefs = build_preferences_from_feedback([
        _row("too_late", "unset", "Account Recovery - Google"),
        _row("unset", "too_high", "Account Recovery - Google"),
        _row("ok", "ok", "Ship invoice"),
    ])
    rules = prefs["schedule"]["topic_rules"]
    assert rules
    assert rules[0]["schedule"] == "too_late"
    assert rules[0]["priority"] == "too_high"
    assert "account recovery" in rules[0]["phrases"]
    assert "event" not in rules[0]
    assert "late_bias" not in prefs["schedule"]
    assert "email_default_shift" not in prefs
    assert "priority" not in prefs

    today = date(2026, 12, 2)
    weekdays = next_weekdays(today, SPRINT_WEEKDAYS)
    loads = {d: 3 for d in weekdays}
    loads[weekdays[-1]] = 0

    similar = place_on_sprint(
        today=today,
        weekdays=weekdays,
        load_by_day=dict(loads),
        tz=ZoneInfo("UTC"),
        priority="medium",
        content_text="Google account recovery steps for your locked account",
        preferences=prefs,
    )
    other = place_on_sprint(
        today=today,
        weekdays=weekdays,
        load_by_day=dict(loads),
        tz=ZoneInfo("UTC"),
        priority="medium",
        content_text="Read the hardware newsletter about cameras.",
        preferences=prefs,
    )
    assert similar in weekdays[:2]
    assert other == weekdays[-1]
    assert topic_schedule_constraint(prefs, "weekly team newsletter") is None
    assert apply_topic_priority(prefs, "Google account recovery", "high") == "medium"
    assert apply_topic_priority(prefs, "weekly team newsletter", "high") == "high"
    assert "Account Recovery" in few_shot_prompt_block(
        prefs, "Please finish account recovery today"
    )
    assert few_shot_prompt_block(prefs, "Refactor logging helpers") == ""
    assert few_shot_prompt_block(prefs) == ""


def test_too_early_only_shifts_the_matching_task_later():
    prefs = build_preferences_from_feedback([
        _row("too_early", "unset", "Surface Price Protection"),
    ])
    today = date(2026, 12, 2)
    weekdays = next_weekdays(today, SPRINT_WEEKDAYS)
    loads = {d: 0 for d in weekdays}
    loads[weekdays[0]] = 0

    matching = place_on_sprint(
        today=today,
        weekdays=weekdays,
        load_by_day=dict(loads),
        tz=ZoneInfo("UTC"),
        priority="medium",
        content_text="Surface price protection plan details",
        preferences=prefs,
    )
    other = place_on_sprint(
        today=today,
        weekdays=weekdays,
        load_by_day=dict(loads),
        tz=ZoneInfo("UTC"),
        priority="medium",
        content_text="Refactor logging helpers when convenient.",
        preferences=prefs,
    )
    assert matching in weekdays[2:]
    assert other == weekdays[0]
