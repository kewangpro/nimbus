from typing import List, Optional
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.models.task_feedback import TaskFeedback


async def get_by_user_issue(
    db: AsyncSession, *, user_id: UUID, issue_id: UUID
) -> Optional[TaskFeedback]:
    result = await db.execute(
        select(TaskFeedback).where(
            TaskFeedback.user_id == user_id,
            TaskFeedback.issue_id == issue_id,
        )
    )
    return result.scalars().first()


async def list_for_user(
    db: AsyncSession, *, user_id: UUID, limit: int = 50
) -> List[TaskFeedback]:
    result = await db.execute(
        select(TaskFeedback)
        .where(TaskFeedback.user_id == user_id)
        .order_by(TaskFeedback.updated_at.desc())
        .limit(limit)
    )
    return list(result.scalars().all())


async def upsert(
    db: AsyncSession,
    *,
    user_id: UUID,
    issue_id: UUID,
    schedule_rating: str,
    priority_rating: str,
    comment: Optional[str] = None,
    context: Optional[dict] = None,
) -> TaskFeedback:
    existing = await get_by_user_issue(db, user_id=user_id, issue_id=issue_id)
    if existing:
        existing.schedule_rating = schedule_rating
        existing.priority_rating = priority_rating
        existing.comment = comment
        if context is not None:
            existing.context = context
        db.add(existing)
        await db.commit()
        await db.refresh(existing)
        return existing

    obj = TaskFeedback(
        user_id=user_id,
        issue_id=issue_id,
        schedule_rating=schedule_rating,
        priority_rating=priority_rating,
        comment=comment,
        context=context,
    )
    db.add(obj)
    await db.commit()
    await db.refresh(obj)
    return obj
