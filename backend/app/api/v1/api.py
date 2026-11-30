from fastapi import APIRouter
from app.api.v1.endpoints import users, auth, issues, ai, uploads, ws, projects, email_oauth, audit_logs, feedback


api_router = APIRouter()
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(users.router, prefix="/users", tags=["users"])
api_router.include_router(issues.router, prefix="/issues", tags=["issues"])
api_router.include_router(projects.router, prefix="/projects", tags=["projects"])
api_router.include_router(ai.router, prefix="/ai", tags=["ai"])
api_router.include_router(uploads.router, prefix="/uploads", tags=["uploads"])
api_router.include_router(ws.router, prefix="/ws", tags=["websocket"])
api_router.include_router(email_oauth.router, prefix="/email-oauth", tags=["email-oauth"])
api_router.include_router(audit_logs.router, prefix="/audit-logs", tags=["audit-logs"])
api_router.include_router(feedback.router, prefix="/feedback", tags=["feedback"])