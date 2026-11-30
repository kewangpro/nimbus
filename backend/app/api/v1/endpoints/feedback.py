from datetime import datetime, timezone
from typing import Any, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.api import deps
from app.core.feedback_learning import recompute_user_preferences
from app.core.scheduling import zoneinfo_for_user
from app.crud import crud_audit, crud_feedback, crud_issue
from app.models.audit_log import AuditLog
from app.models.user import User
from app.schemas.feedback import TaskFeedback, TaskFeedbackCreate

router = APIRouter()


async def _infer_source(db: AsyncSession, issue_id: UUID) -> str:
    result = await db.execute(
        select(AuditLog)
        .where(
            AuditLog.entity_id == issue_id,
            AuditLog.action.in_(
                ["email.task_created", "email.task_created_manual", "issue.create"]
            ),
        )
        .order_by(AuditLog.created_at.asc())
        .limit(5)
    )
    rows = list(result.scalars().all())
    for row in rows:
        action = row.action or ""
        details = row.details or {}
        if action.startswith("email.task_created"):
            return details.get("source") or "email"
        if action == "issue.create" and details.get("via") == "planner":
            return "planner"
    return "manual"


async def _last_ai_schedule_meta(db: AsyncSession, issue_id: UUID) -> dict:
    result = await db.execute(
        select(AuditLog)
        .where(
            AuditLog.entity_id == issue_id,
            AuditLog.action == "issue.update",
        )
        .order_by(AuditLog.created_at.desc())
        .limit(30)
    )
    for row in result.scalars().all():
        details = row.details or {}
        if details.get("via") != "ai_scheduler":
            continue
        return {
            "last_ai_schedule_at": row.created_at.isoformat() if row.created_at else None,
            "placement_reason": details.get("placement_reason"),
            "previous_due_date": details.get("previous_due_date"),
            "new_due_date": details.get("new_due_date"),
        }
    return {}


def _serialize_dt(value: Any) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


@router.post("/task", response_model=TaskFeedback)
async def upsert_task_feedback(
    *,
    db: AsyncSession = Depends(deps.get_db),
    body: TaskFeedbackCreate,
    current_user: User = Depends(deps.get_current_active_user),
) -> Any:
    """Upsert schedule/priority feedback for an issue (explicit Feedback button)."""
    issue = await crud_issue.get(db, id=body.issue_id)
    if not issue:
        raise HTTPException(status_code=404, detail="Issue not found")

    if body.schedule_rating == "unset" and body.priority_rating == "unset" and not body.comment:
        raise HTTPException(
            status_code=400,
            detail="Provide a schedule rating, priority rating, or comment.",
        )

    tz = zoneinfo_for_user(current_user)
    now = datetime.now(tz)
    was_overdue = False
    if issue.due_date is not None:
        due = issue.due_date
        if due.tzinfo is None:
            due = due.replace(tzinfo=timezone.utc)
        was_overdue = due.astimezone(tz).date() < now.date()

    days_from_create = None
    if issue.created_at and issue.due_date:
        created = issue.created_at
        due = issue.due_date
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        if due.tzinfo is None:
            due = due.replace(tzinfo=timezone.utc)
        days_from_create = (due.astimezone(tz).date() - created.astimezone(tz).date()).days

    ai_meta = await _last_ai_schedule_meta(db, issue.id)
    context = {
        "title": issue.title,
        "due_date": _serialize_dt(issue.due_date),
        "priority": str(issue.priority) if issue.priority is not None else None,
        "status": str(issue.status) if issue.status is not None else None,
        "created_at": _serialize_dt(issue.created_at),
        "source": await _infer_source(db, issue.id),
        "days_from_create_to_due": days_from_create,
        "was_overdue_at_feedback": was_overdue,
        **ai_meta,
    }

    feedback = await crud_feedback.upsert(
        db,
        user_id=current_user.id,
        issue_id=issue.id,
        schedule_rating=body.schedule_rating,
        priority_rating=body.priority_rating,
        comment=(body.comment or "").strip() or None,
        context=context,
    )

    await recompute_user_preferences(db, current_user)

    await crud_audit.log_action(
        db,
        action="task.feedback",
        user_id=current_user.id,
        entity_type="issue",
        entity_id=issue.id,
        details={
            "title": issue.title,
            "schedule_rating": body.schedule_rating,
            "priority_rating": body.priority_rating,
        },
    )
    return feedback


@router.get("/task/{issue_id}", response_model=Optional[TaskFeedback])
async def get_task_feedback(
    *,
    db: AsyncSession = Depends(deps.get_db),
    issue_id: UUID,
    current_user: User = Depends(deps.get_current_active_user),
) -> Any:
    """Return the current user's feedback for an issue, if any."""
    return await crud_feedback.get_by_user_issue(
        db, user_id=current_user.id, issue_id=issue_id
    )
