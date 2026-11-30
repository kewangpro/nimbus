from datetime import date
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from app.core.feedback_learning import (
    build_preferences_from_feedback,
    few_shot_prompt_block,
    user_prefers_early_for_content,
)
from app.core.scheduling import (
    SPRINT_WEEKDAYS,
    next_weekdays,
    place_on_sprint,
)


def test_build_preferences_late_bias_and_keywords():
    rows = [
        SimpleNamespace(
            schedule_rating="too_late",
            priority_rating="ok",
            context={"title": "Upcoming Earnings Reports", "source": "email", "priority": "medium"},
        ),
        SimpleNamespace(
            schedule_rating="too_late",
            priority_rating="too_high",
            context={"title": "Apple AirPods newsletter", "source": "email", "priority": "medium"},
        ),
        SimpleNamespace(
            schedule_rating="ok",
            priority_rating="ok",
            context={"title": "Ship invoice", "source": "manual", "priority": "high"},
        ),
    ]
    prefs = build_preferences_from_feedback(rows)
    assert prefs["schedule"]["late_bias"] > 0.5
    assert "earnings" in prefs["schedule"]["prefer_early_keywords"] or "upcoming" in prefs["schedule"]["prefer_early_keywords"]
    assert prefs["feedback_count"] == 3
    assert few_shot_prompt_block(prefs)


def test_learned_prefs_prefer_early_for_similar_content():
    prefs = {
        "schedule": {
            "late_bias": 0.6,
            "prefer_early_keywords": ["earnings", "upcoming"],
            "shrink_pool": True,
        }
    }
    content = "Upcoming Earnings Reports\nJefferies (09/28)"
    assert user_prefers_early_for_content(prefs, content) is True

    today = date(2026, 11, 10)
    weekdays = next_weekdays(today, SPRINT_WEEKDAYS)
    loads = {d: 5 for d in weekdays}
    loads[weekdays[9]] = 0
    chosen = place_on_sprint(
        today=today,
        weekdays=weekdays,
        load_by_day=loads,
        tz=ZoneInfo("UTC"),
        priority="medium",
        content_text=content,
        preferences=prefs,
    )
    assert chosen in weekdays[:2]
