from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import check_database_health, get_db
from app.core.security import AuthenticatedUser, check_rate_limit, get_current_user
from app.integrations.ai.adapter import IntegrationNotConfiguredError, ai_adapter
from app.integrations.compiler.adapter import compiler_adapter
from app.integrations.payments.cashfree import cashfree_adapter
from app.services.entitlements import enforce_entitlement, get_effective_subscription, get_usage_summary
from app.models.career_portfolio import AptitudeAttempt, Portfolio, Resume
from app.models.codelab import CodeSubmission, CodingAttempt, CodingStreak, StudentCourseProgress
from app.models.mentor_projects import LearningRoadmap, RoadmapTask, StudentProject, StudentSkill
from app.models.shared import (
    AuditLog,
    ConsentRecord,
    LearningActivity,
    Notification,
    StudentAchievement,
    StudentProfile,
    UsageEvent,
    UserPreference,
)
from app.models.study import Document, QuizAttempt
from app.services.activity import ensure_student_profile

router = APIRouter(tags=["Shared & Dashboard"])


class ProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(None, min_length=1, max_length=200)
    college: Optional[str] = Field(None, max_length=255)
    degree: Optional[str] = Field(None, max_length=120)
    department: Optional[str] = Field(None, max_length=120)
    graduation_year: Optional[int] = Field(None, ge=2020, le=2035)
    bio: Optional[str] = Field(None, max_length=1500)
    github_url: Optional[str] = Field(None, max_length=500)
    linkedin_url: Optional[str] = Field(None, max_length=500)
    preferred_language: Optional[str] = Field(None, pattern="^(en|ta)$")
    target_role: Optional[str] = Field(None, max_length=160)


class PreferencesUpdateRequest(BaseModel):
    theme: Optional[str] = Field(None, pattern="^(light|dark)$")
    language: Optional[str] = Field(None, pattern="^(en|ta)$")
    ollie_tour_completed: Optional[bool] = None
    ollie_tips_enabled: Optional[bool] = None
    reduced_motion: Optional[bool] = None
    email_notifications: Optional[bool] = None


class OllieChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    context_module: str = Field(default="dashboard", max_length=64)
    language: str = Field(default="en", pattern="^(en|ta)$")


def _serialize_profile(p: StudentProfile, role: str) -> dict:
    return {
        "id": p.id,
        "user_id": p.user_id,
        "email": p.email,
        "full_name": p.full_name,
        "college": p.college,
        "degree": p.degree,
        "department": p.department,
        "graduation_year": p.graduation_year,
        "bio": p.bio,
        "avatar_url": p.avatar_url,
        "github_url": p.github_url,
        "linkedin_url": p.linkedin_url,
        "preferred_language": p.preferred_language,
        "target_role": p.target_role,
        "role": role,
        "created_at": p.created_at.isoformat() if p.created_at else None,
        "updated_at": p.updated_at.isoformat() if p.updated_at else None,
    }


@router.get("/health")
def health_check():
    settings = get_settings()
    return {
        "status": "ok",
        "service": settings.app_name,
        "environment": settings.environment,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "database": check_database_health(),
        "integrations": {
            "supabase_auth": {
                "configured": settings.supabase_configured,
                "jwks_url_set": bool(settings.resolved_jwks_url),
            },
            "storage": {
                "backend": settings.storage_backend,
                "configured": settings.storage_configured,
            },
            "ai": ai_adapter.status(),
            "compiler": compiler_adapter.status(),
            "payments": cashfree_adapter.status(),
        },
    }


@router.get("/auth/profile")
def get_auth_profile(
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = ensure_student_profile(db, user)
    prefs = db.query(UserPreference).filter(UserPreference.user_id == user.id).first()
    return {
        "profile": _serialize_profile(profile, user.role),
        "preferences": {
            "theme": prefs.theme if prefs else "light",
            "language": prefs.language if prefs else "en",
            "ollie_tour_completed": prefs.ollie_tour_completed if prefs else False,
            "ollie_tips_enabled": prefs.ollie_tips_enabled if prefs else True,
            "reduced_motion": prefs.reduced_motion if prefs else False,
            "email_notifications": prefs.email_notifications if prefs else True,
        },
    }


@router.get("/profile")
def get_profile(
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = ensure_student_profile(db, user)
    return _serialize_profile(profile, user.role)


@router.put("/profile")
def update_profile(
    payload: ProfileUpdateRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = ensure_student_profile(db, user)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(profile, field, value)
    db.commit()
    db.refresh(profile)
    return _serialize_profile(profile, user.role)


@router.put("/preferences")
def update_preferences(
    payload: PreferencesUpdateRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ensure_student_profile(db, user)
    prefs = db.query(UserPreference).filter(UserPreference.user_id == user.id).first()
    if not prefs:
        prefs = UserPreference(user_id=user.id)
        db.add(prefs)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(prefs, field, value)
    db.commit()
    db.refresh(prefs)
    return {
        "theme": prefs.theme,
        "language": prefs.language,
        "ollie_tour_completed": prefs.ollie_tour_completed,
        "ollie_tips_enabled": prefs.ollie_tips_enabled,
        "reduced_motion": prefs.reduced_motion,
        "email_notifications": prefs.email_notifications,
    }


@router.get("/dashboard")
def get_dashboard(
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = ensure_student_profile(db, user)
    docs_count = db.query(func.count(Document.id)).filter(Document.user_id == user.id).scalar() or 0
    quizzes_count = db.query(func.count(QuizAttempt.id)).filter(QuizAttempt.user_id == user.id).scalar() or 0
    lessons_completed = (
        db.query(func.count(StudentCourseProgress.id))
        .filter(StudentCourseProgress.user_id == user.id, StudentCourseProgress.completed.is_(True))
        .scalar()
        or 0
    )
    problems_solved = (
        db.query(func.count(CodingAttempt.id))
        .filter(CodingAttempt.user_id == user.id, CodingAttempt.status == "solved")
        .scalar()
        or 0
    )
    projects_count = db.query(func.count(StudentProject.id)).filter(StudentProject.user_id == user.id).scalar() or 0
    aptitude_count = db.query(func.count(AptitudeAttempt.id)).filter(AptitudeAttempt.user_id == user.id).scalar() or 0
    roadmap_tasks_done = (
        db.query(func.count(RoadmapTask.id))
        .filter(RoadmapTask.user_id == user.id, RoadmapTask.is_completed.is_(True))
        .scalar()
        or 0
    )
    roadmap_tasks_total = db.query(func.count(RoadmapTask.id)).filter(RoadmapTask.user_id == user.id).scalar() or 0
    streak = db.query(CodingStreak).filter(CodingStreak.user_id == user.id).first()
    portfolio = db.query(Portfolio).filter(Portfolio.user_id == user.id).first()
    recent_activity = (
        db.query(LearningActivity)
        .filter(LearningActivity.user_id == user.id)
        .order_by(LearningActivity.created_at.desc())
        .limit(8)
        .all()
    )
    achievements = (
        db.query(StudentAchievement)
        .filter(StudentAchievement.user_id == user.id)
        .order_by(StudentAchievement.unlocked_at.desc())
        .limit(6)
        .all()
    )

    return {
        "profile": _serialize_profile(profile, user.role),
        "plan": get_effective_subscription(db, user.id)[1]["code"],
        "usage": get_usage_summary(db, user.id),
        "stats": {
            "documents_uploaded": docs_count,
            "quizzes_completed": quizzes_count,
            "lessons_completed": lessons_completed,
            "problems_solved": problems_solved,
            "projects_submitted": projects_count,
            "aptitude_attempts": aptitude_count,
            "roadmap_tasks_completed": roadmap_tasks_done,
            "roadmap_tasks_total": roadmap_tasks_total,
            "current_streak": streak.current_streak if streak else 0,
            "longest_streak": streak.longest_streak if streak else 0,
            "portfolio_public": portfolio.is_public if portfolio else False,
            "portfolio_slug": portfolio.slug if portfolio else None,
        },
        "recent_activity": [
            {
                "id": a.id,
                "module": a.module,
                "activity_type": a.activity_type,
                "activity_date": a.activity_date,
                "points": a.points,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in recent_activity
        ],
        "achievements": [
            {"code": ac.code, "title": ac.title, "description": ac.description}
            for ac in achievements
        ],
        "integrations": {
            "ai_configured": ai_adapter.is_configured,
            "compiler_configured": compiler_adapter.is_configured,
        },
    }


@router.get("/notifications")
def list_notifications(
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(Notification)
        .filter(Notification.user_id == user.id)
        .order_by(Notification.created_at.desc())
        .limit(40)
        .all()
    )
    return [
        {
            "id": n.id,
            "title": n.title,
            "message": n.message,
            "category": n.category,
            "link": n.link,
            "is_read": n.is_read,
            "created_at": n.created_at.isoformat() if n.created_at else None,
        }
        for n in rows
    ]


@router.patch("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = (
        db.query(Notification)
        .filter(Notification.id == notification_id, Notification.user_id == user.id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Notification not found.")
    row.is_read = True
    db.commit()
    return {"id": row.id, "is_read": True}


@router.get("/account")
def get_account_summary(
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = ensure_student_profile(db, user)
    consents = db.query(ConsentRecord).filter(ConsentRecord.user_id == user.id).all()
    usage_total = db.query(func.count(UsageEvent.id)).filter(UsageEvent.user_id == user.id).scalar() or 0
    return {
        "profile": _serialize_profile(profile, user.role),
        "usage_events_count": usage_total,
        "consents": [
            {"type": c.consent_type, "version": c.version, "granted": c.granted, "created_at": c.created_at.isoformat()}
            for c in consents
        ],
    }


@router.get("/account/export")
def export_account_data(
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """DPDP-aligned personal data export returning only the authenticated student's records."""
    profile = db.query(StudentProfile).filter(StudentProfile.user_id == user.id).first()
    docs = db.query(Document).filter(Document.user_id == user.id).all()
    submissions = db.query(CodeSubmission).filter(CodeSubmission.user_id == user.id).all()
    skills = db.query(StudentSkill).filter(StudentSkill.user_id == user.id).all()
    roadmaps = db.query(LearningRoadmap).filter(LearningRoadmap.user_id == user.id).all()
    projects = db.query(StudentProject).filter(StudentProject.user_id == user.id).all()
    resumes = db.query(Resume).filter(Resume.user_id == user.id).all()
    return {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "user_id": user.id,
        "profile": _serialize_profile(profile, user.role) if profile else None,
        "documents": [{"id": d.id, "title": d.title, "status": d.status} for d in docs],
        "code_submissions_count": len(submissions),
        "skills": [{"name": s.skill_name, "proficiency": s.proficiency} for s in skills],
        "roadmaps": [{"id": r.id, "title": r.title, "target_role": r.target_role} for r in roadmaps],
        "projects": [{"id": p.id, "title": p.title, "status": p.status} for p in projects],
        "resumes": [{"id": r.id, "title": r.title} for r in resumes],
    }


@router.delete("/account", status_code=status.HTTP_200_OK)
def delete_account_data(
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Deletes application data owned by the authenticated user. Supabase Auth deletion requires admin dashboard or edge function."""
    for model in (
        Notification, LearningActivity, UsageEvent, ConsentRecord, StudentAchievement,
        Document, CodeSubmission, CodingAttempt, CodingStreak, StudentCourseProgress,
        StudentSkill, LearningRoadmap, StudentProject, AptitudeAttempt, Resume, Portfolio,
        UserPreference, StudentProfile,
    ):
        db.query(model).filter(model.user_id == user.id).delete(synchronize_session=False)
    db.add(AuditLog(actor_id=user.id, action="account_data_deleted", target_type="user", target_id=user.id))
    db.commit()
    return {
        "deleted": True,
        "note": "Your StudentOS AI application records have been removed. To permanently remove your login identity from Supabase Auth, contact support or delete your account via Supabase Auth admin.",
    }


@router.post("/ollie/chat")
async def ollie_companion_chat(
    payload: OllieChatRequest,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    check_rate_limit(request, scope="ollie_chat", limit_per_minute=20)
    enforce_entitlement(db, user.id, "ai_chats_per_day", "AI Chat")
    if not ai_adapter.is_configured:
        return {
            "configured": False,
            "reply": None,
            "message": (
                "Ollie's AI brain isn't connected yet. Add AI_PROVIDER and AI_PROVIDER_API_KEY "
                "in backend/.env to enable real AI chat."
            ),
        }

    lang_hint = "Respond in Tamil (technical terms may stay in English)." if payload.language == "ta" else "Respond in warm, concise English."
    system_prompt = (
        "You are Ollie, the Wise Owl study buddy for StudentOS AI. "
        "You are warm, encouraging, concise, and practical. Never claim to have performed "
        "database actions or opened files you didn't actually access. "
        f"Current page/module: {payload.context_module}. {lang_hint}"
    )
    try:
        reply = await ai_adapter.chat(
            messages=[{"role": "user", "content": payload.message}],
            system_prompt=system_prompt,
            temperature=0.5,
            max_tokens=512,
        )
        db.add(UsageEvent(user_id=user.id, event_type="ollie_chat", provider=ai_adapter.settings.ai_provider))
        db.commit()
        return {"configured": True, "reply": reply}
    except IntegrationNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"AI provider error: {exc}") from exc
