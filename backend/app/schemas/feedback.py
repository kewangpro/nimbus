from datetime import datetime
from typing import Any, Dict, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class TaskFeedbackCreate(BaseModel):
    issue_id: UUID
    schedule_rating: str = Field(default="unset", pattern="^(ok|too_late|too_early|unset)$")
    priority_rating: str = Field(default="unset", pattern="^(ok|too_high|too_low|unset)$")
    comment: Optional[str] = Field(default=None, max_length=500)


class TaskFeedback(BaseModel):
    id: UUID
    user_id: UUID
    issue_id: UUID
    schedule_rating: str
    priority_rating: str
    comment: Optional[str] = None
    context: Optional[Dict[str, Any]] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True
