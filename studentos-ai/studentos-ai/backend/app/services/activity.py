from __future__ import annotations

import re
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser
from app.models.career_portfolio import Portfolio
from app.models.codelab import CodingStreak
from app.models.shared import (
    LearningActivity,
    Notification,
    StudentAchievement,
    StudentProfile,
    UserPreference,
    UserRole,
)


def _slugify(value: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return s[:48] or "student"


def ensure_student_profile(db: Session, user: AuthenticatedUser) -> StudentProfile:
    """
    Idempotently provision StudentProfile, UserPreference, UserRole, CodingStreak,
    and private Portfolio for an authenticated Supabase UUID.
    Duplicate profile creation cannot occur (unique user_id constraint + check).
    """
    profile = db.query(StudentProfile).filter(StudentProfile.user_id == user.id).first()
    if profile:
        return profile

    profile = StudentProfile(
        user_id=user.id,
        email=user.email,
        full_name=user.full_name or "Student",
        preferred_language="en",
    )
    db.add(profile)

    if not db.query(UserPreference).filter(UserPreference.user_id == user.id).first():
        db.add(UserPreference(user_id=user.id))

    if not db.query(UserRole).filter(UserRole.user_id == user.id).first():
        db.add(UserRole(user_id=user.id, role=user.role))

    if not db.query(CodingStreak).filter(CodingStreak.user_id == user.id).first():
        db.add(CodingStreak(user_id=user.id, current_streak=0, longest_streak=0))

    if not db.query(Portfolio).filter(Portfolio.user_id == user.id).first():
        base_slug = _slugify(user.full_name or user.email.split("@")[0] or "student")
        slug = f"{base_slug}-{user.id[:6]}"
        db.add(Portfolio(user_id=user.id, slug=slug, headline="Engineering Student", is_public=False))

    db.add(
        Notification(
            user_id=user.id,
            title="Welcome to StudentOS AI!",
            message="Hey there! Ollie is ready to help you study, code, evaluate projects, and plan your career.",
            category="welcome",
            link="/dashboard",
        )
    )
    db.commit()
    db.refresh(profile)
    return profile


def log_activity(
    db: Session,
    user_id: str,
    module: str,
    activity_type: str,
    duration_minutes: int = 5,
    points: int = 10,
    metadata: dict | None = None,
) -> None:
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    db.add(
        LearningActivity(
            user_id=user_id,
            module=module,
            activity_type=activity_type,
            activity_date=today,
            duration_minutes=duration_minutes,
            points=points,
            metadata_json=metadata,
        )
    )
    db.flush()


def update_coding_streak(db: Session, user_id: str) -> CodingStreak:
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    streak = db.query(CodingStreak).filter(CodingStreak.user_id == user_id).first()
    if not streak:
        streak = CodingStreak(user_id=user_id, current_streak=1, longest_streak=1, last_active_date=today)
        db.add(streak)
        return streak
    if streak.last_active_date == today:
        return streak
    if streak.last_active_date:
        prev = datetime.strptime(streak.last_active_date, "%Y-%m-%d").date()
        curr = datetime.strptime(today, "%Y-%m-%d").date()
        if (curr - prev).days == 1:
            streak.current_streak += 1
        else:
            streak.current_streak = 1
    else:
        streak.current_streak = 1
    streak.longest_streak = max(streak.longest_streak, streak.current_streak)
    streak.last_active_date = today
    return streak


def unlock_achievement(db: Session, user_id: str, code: str, title: str, description: str) -> bool:
    existing = (
        db.query(StudentAchievement)
        .filter(StudentAchievement.user_id == user_id, StudentAchievement.code == code)
        .first()
    )
    if existing:
        return False
    db.add(StudentAchievement(user_id=user_id, code=code, title=title, description=description))
    db.add(
        Notification(
            user_id=user_id,
            title=f"Achievement Unlocked: {title}",
            message=description,
            category="achievement",
            link="/analytics",
        )
    )
    return True
