import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.crud import crud_issue, crud_project, crud_user
from app.schemas.project import ProjectCreate
from app.schemas.issue import IssueCreate


@pytest.mark.asyncio
async def test_task_feedback_upsert_and_get(
    client: AsyncClient, normal_user_token_headers: dict, db: AsyncSession
) -> None:
    user = await crud_user.get_by_email(db, email="user@example.com")
    project = await crud_project.create(
        db, obj_in=ProjectCreate(name="Feedback Project"), owner_id=user.id
    )
    issue = await crud_issue.create(
        db,
        obj_in=IssueCreate(
            title="Upcoming Earnings Reports",
            description="Review Jefferies (09/28)",
            project_id=project.id,
            priority="medium",
        ),
        owner_id=user.id,
    )

    missing = await client.get(
        f"/api/v1/feedback/task/{issue.id}", headers=normal_user_token_headers
    )
    assert missing.status_code == 200
    assert missing.json() is None

    created = await client.post(
        "/api/v1/feedback/task",
        headers=normal_user_token_headers,
        json={
            "issue_id": str(issue.id),
            "schedule_rating": "too_late",
            "priority_rating": "ok",
            "comment": "Should have been earlier",
        },
    )
    assert created.status_code == 200
    data = created.json()
    assert data["schedule_rating"] == "too_late"
    assert data["priority_rating"] == "ok"
    assert data["context"]["title"] == "Upcoming Earnings Reports"

    await db.refresh(user)
    assert user.preferences
    assert user.preferences.get("feedback_count", 0) >= 1
    assert "schedule" in user.preferences

    updated = await client.post(
        "/api/v1/feedback/task",
        headers=normal_user_token_headers,
        json={
            "issue_id": str(issue.id),
            "schedule_rating": "ok",
            "priority_rating": "too_high",
        },
    )
    assert updated.status_code == 200
    assert updated.json()["schedule_rating"] == "ok"
    assert updated.json()["priority_rating"] == "too_high"

    fetched = await client.get(
        f"/api/v1/feedback/task/{issue.id}", headers=normal_user_token_headers
    )
    assert fetched.status_code == 200
    assert fetched.json()["priority_rating"] == "too_high"


@pytest.mark.asyncio
async def test_task_feedback_requires_signal(
    client: AsyncClient, normal_user_token_headers: dict, db: AsyncSession
) -> None:
    user = await crud_user.get_by_email(db, email="user@example.com")
    project = await crud_project.create(
        db, obj_in=ProjectCreate(name="Empty Feedback"), owner_id=user.id
    )
    issue = await crud_issue.create(
        db,
        obj_in=IssueCreate(title="No signal", project_id=project.id),
        owner_id=user.id,
    )
    res = await client.post(
        "/api/v1/feedback/task",
        headers=normal_user_token_headers,
        json={
            "issue_id": str(issue.id),
            "schedule_rating": "unset",
            "priority_rating": "unset",
        },
    )
    assert res.status_code == 400
