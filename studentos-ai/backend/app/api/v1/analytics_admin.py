from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import AuthenticatedUser, get_current_user, require_admin
from app.models.career_portfolio import AptitudeAttempt, InternshipListing, Resume
from app.models.codelab import (
    CodeSubmission,
    CodingAttempt,
    CodingProblem,
    CodingStreak,
    Course,
    StudentCourseProgress,
)
from app.models.mentor_projects import AssessmentAttempt, LearningRoadmap, StudentProject, StudentSkill
from app.models.shared import AuditLog, LearningActivity, StudentAchievement, StudentProfile, UsageEvent, UserRole
from app.models.study import Document, QuizAttempt
from app.services.entitlements import get_effective_subscription, get_usage_summary

router = APIRouter(tags=["Analytics & Admin"])


def _activity_by_day(rows: list[LearningActivity]) -> list[dict]:
    counter: Counter[str] = Counter()
    for r in rows:
        counter[r.activity_date] += r.points
    return [{"date": d, "points": pts} for d, pts in sorted(counter.items())]


@router.get("/analytics/overview")
def analytics_overview(
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    activity = db.query(LearningActivity).filter(LearningActivity.user_id == user.id).all()
    streak = db.query(CodingStreak).filter(CodingStreak.user_id == user.id).first()
    achievements = db.query(StudentAchievement).filter(StudentAchievement.user_id == user.id).all()
    _sub, eff_plan = get_effective_subscription(db, user.id)
    return {
        "plan": eff_plan["code"],
        "analytics_tier": eff_plan.get("limits", {}).get("analytics_tier", "basic"),
        "usage": get_usage_summary(db, user.id),
        "total_points": sum(a.points for a in activity),
        "total_minutes": sum(a.duration_minutes for a in activity),
        "total_actions": len(activity),
        "current_streak": streak.current_streak if streak else 0,
        "longest_streak": streak.longest_streak if streak else 0,
        "daily_points": _activity_by_day(activity),
        "by_module": dict(Counter(a.module for a in activity)),
        "achievements": [
            {"code": ac.code, "title": ac.title, "description": ac.description, "unlocked_at": ac.unlocked_at.isoformat()}
            for ac in achievements
        ],
    }


@router.get("/analytics/learning")
def analytics_learning(
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    docs = db.query(func.count(Document.id)).filter(Document.user_id == user.id).scalar() or 0
    attempts = db.query(QuizAttempt).filter(QuizAttempt.user_id == user.id).all()
    lessons = db.query(func.count(StudentCourseProgress.id)).filter(StudentCourseProgress.user_id == user.id).scalar() or 0
    avg_quiz = round(sum(a.percentage for a in attempts) / len(attempts), 1) if attempts else 0.0
    return {
        "documents_uploaded": docs,
        "quizzes_taken": len(attempts),
        "average_quiz_score": avg_quiz,
        "lessons_completed": lessons,
    }


@router.get("/analytics/coding")
def analytics_coding(
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    subs = db.query(CodeSubmission).filter(CodeSubmission.user_id == user.id).all()
    solved = (
        db.query(func.count(CodingAttempt.id))
        .filter(CodingAttempt.user_id == user.id, CodingAttempt.status == "solved")
        .scalar()
        or 0
    )
    accepted = sum(1 for s in subs if s.verdict == "Accepted")
    return {
        "problems_solved": solved,
        "total_submissions": len(subs),
        "accepted_submissions": accepted,
        "accuracy_percent": round((accepted / len(subs)) * 100.0, 1) if subs else 0.0,
        "by_language": dict(Counter(s.language for s in subs)),
    }


@router.get("/analytics/skills")
def analytics_skills(
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    skills = db.query(StudentSkill).filter(StudentSkill.user_id == user.id).all()
    assessments = db.query(func.count(AssessmentAttempt.id)).filter(AssessmentAttempt.user_id == user.id).scalar() or 0
    roadmaps = db.query(func.count(LearningRoadmap.id)).filter(LearningRoadmap.user_id == user.id).scalar() or 0
    return {
        "assessments_completed": assessments,
        "roadmaps_created": roadmaps,
        "skills": [{"skill_name": s.skill_name, "proficiency": s.proficiency} for s in skills],
        "weak_areas": [s.skill_name for s in skills if s.proficiency < 70],
    }


@router.get("/analytics/career")
def analytics_career(
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    apt = db.query(AptitudeAttempt).filter(AptitudeAttempt.user_id == user.id).all()
    resumes = db.query(func.count(Resume.id)).filter(Resume.user_id == user.id).scalar() or 0
    projects = db.query(func.count(StudentProject.id)).filter(StudentProject.user_id == user.id).scalar() or 0
    return {
        "aptitude_attempts": len(apt),
        "average_aptitude_score": round(sum(a.percentage for a in apt) / len(apt), 1) if apt else 0.0,
        "resumes_created": resumes,
        "projects_submitted": projects,
    }


# --- Admin Panel (strict server-side role check) ---
class RoleUpdateRequest(BaseModel):
    role: str = Field(..., pattern="^(student|mentor|admin)$")


class InternshipCreateRequest(BaseModel):
    company: str = Field(..., min_length=2, max_length=160)
    role: str = Field(..., min_length=2, max_length=200)
    location: str = Field(..., min_length=2, max_length=160)
    work_mode: str = Field(default="remote", pattern="^(remote|hybrid|onsite)$")
    eligibility: Optional[str] = None
    stipend: Optional[str] = None
    deadline: Optional[str] = None
    source_url: str = Field(..., min_length=8, max_length=500)


@router.get("/admin/overview")
def admin_overview(
    _admin: AuthenticatedUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    usage_rows = db.query(UsageEvent.event_type, func.count(UsageEvent.id)).group_by(UsageEvent.event_type).all()
    return {
        "users_count": db.query(func.count(StudentProfile.id)).scalar() or 0,
        "documents_count": db.query(func.count(Document.id)).scalar() or 0,
        "courses_count": db.query(func.count(Course.id)).scalar() or 0,
        "problems_count": db.query(func.count(CodingProblem.id)).scalar() or 0,
        "submissions_count": db.query(func.count(CodeSubmission.id)).scalar() or 0,
        "internships_count": db.query(func.count(InternshipListing.id)).scalar() or 0,
        "usage_breakdown": {event: count for event, count in usage_rows},
    }


@router.get("/admin/users")
def admin_list_users(
    _admin: AuthenticatedUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    profiles = db.query(StudentProfile).order_by(StudentProfile.created_at.desc()).limit(100).all()
    roles = {r.user_id: r.role for r in db.query(UserRole).all()}
    return [
        {
            "user_id": p.user_id,
            "email": p.email,
            "full_name": p.full_name,
            "college": p.college,
            "role": roles.get(p.user_id, "student"),
            "created_at": p.created_at.isoformat() if p.created_at else None,
        }
        for p in profiles
    ]


@router.patch("/admin/users/{user_id}/role")
def admin_update_role(
    user_id: str,
    payload: RoleUpdateRequest,
    admin: AuthenticatedUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    role_row = db.query(UserRole).filter(UserRole.user_id == user_id).first()
    if not role_row:
        role_row = UserRole(user_id=user_id, role=payload.role, assigned_by=admin.id)
        db.add(role_row)
    else:
        role_row.role = payload.role
        role_row.assigned_by = admin.id
    db.add(AuditLog(actor_id=admin.id, action="role_updated", target_type="user", target_id=user_id, details={"role": payload.role}))
    db.commit()
    return {"user_id": user_id, "role": payload.role}


@router.post("/admin/internships", status_code=status.HTTP_201_CREATED)
def admin_create_internship(
    payload: InternshipCreateRequest,
    admin: AuthenticatedUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    item = InternshipListing(
        **payload.model_dump(),
        is_verified=True,
        last_verified_date=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
    )
    db.add(item)
    db.add(AuditLog(actor_id=admin.id, action="internship_created", target_type="internship", target_id=item.company))
    db.commit()
    db.refresh(item)
    return {"id": item.id, "company": item.company, "role": item.role}
