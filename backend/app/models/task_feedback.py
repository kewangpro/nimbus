import enum
import uuid

from sqlalchemy import Column, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.sql import func
from sqlalchemy import JSON

from app.db.base import Base


class ScheduleRating(str, enum.Enum):
    OK = "ok"
    TOO_LATE = "too_late"
    TOO_EARLY = "too_early"
    UNSET = "unset"


class PriorityRating(str, enum.Enum):
    OK = "ok"
    TOO_HIGH = "too_high"
    TOO_LOW = "too_low"
    UNSET = "unset"


class TaskFeedback(Base):
    __tablename__ = "task_feedback"
    __table_args__ = (
        UniqueConstraint("user_id", "issue_id", name="uq_task_feedback_user_issue"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    issue_id = Column(UUID(as_uuid=True), ForeignKey("issues.id", ondelete="CASCADE"), nullable=False, index=True)
    schedule_rating = Column(String, nullable=False, default=ScheduleRating.UNSET.value)
    priority_rating = Column(String, nullable=False, default=PriorityRating.UNSET.value)
    comment = Column(Text, nullable=True)
    context = Column(JSON().with_variant(JSONB, "postgresql").with_variant(JSON, "sqlite"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
