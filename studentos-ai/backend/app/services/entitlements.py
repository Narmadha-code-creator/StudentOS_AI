from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.billing import SubscriptionPlan, UserSubscription
from app.models.career_portfolio import Resume
from app.models.mentor_projects import LearningRoadmap
from app.models.shared import UsageEvent
from app.models.study import Document, Quiz

# Canonical StudentOS AI plan definitions (INR/month)
DEFAULT_PLANS: list[dict[str, Any]] = [
    {
        "code": "free",
        "name": "Free",
        "price_inr": 0.0,
        "currency": "INR",
        "billing_interval": "month",
        "description": "Essential tools to start learning, coding, and building your student profile.",
        "features": [
            "2 PDF uploads per month in AI Study Room",
            "10 AI tutor/chat requests per day",
            "2 AI-generated quizzes per month",
            "15 sandboxed code executions per day",
            "1 AI Project evaluation per month",
            "1 personalized roadmap & 1 resume",
            "Public student portfolio & basic analytics",
        ],
        "limits": {
            "pdfs_per_month": 2,
            "ai_chats_per_day": 10,
            "quizzes_per_month": 2,
            "code_runs_per_day": 15,
            "project_reviews_per_month": 1,
            "roadmaps_total": 1,
            "resumes_total": 1,
            "mock_interviews_per_month": 2,
            "portfolio_custom_slug": False,
            "analytics_tier": "basic",
        },
        "sort_order": 1,
    },
    {
        "code": "premium",
        "name": "Premium",
        "price_inr": 99.0,
        "currency": "INR",
        "billing_interval": "month",
        "description": "Built for consistent semester prep, daily coding practice, and placement readiness.",
        "features": [
            "20 PDF uploads per month in AI Study Room",
            "100 AI tutor/chat requests per day",
            "20 AI-generated quizzes per month",
            "150 sandboxed code executions per day",
            "10 AI Project evaluations per month",
            "5 roadmaps & 5 resumes",
            "15 mock interview turns/month + custom portfolio slug",
            "Full Growth Analytics across all 7 modules",
        ],
        "limits": {
            "pdfs_per_month": 20,
            "ai_chats_per_day": 100,
            "quizzes_per_month": 20,
            "code_runs_per_day": 150,
            "project_reviews_per_month": 10,
            "roadmaps_total": 5,
            "resumes_total": 5,
            "mock_interviews_per_month": 15,
            "portfolio_custom_slug": True,
            "analytics_tier": "full",
        },
        "sort_order": 2,
    },
    {
        "code": "pro",
        "name": "Pro",
        "price_inr": 199.0,
        "currency": "INR",
        "billing_interval": "month",
        "description": "Maximum limits for power builders, hackathon teams, and intensive placement seasons.",
        "features": [
            "100 PDF uploads per month in AI Study Room",
            "500 AI tutor/chat requests per day",
            "100 AI-generated quizzes per month",
            "500 sandboxed code executions per day",
            "50 AI Project evaluations per month",
            "Unlimited roadmaps & unlimited resumes",
            "Unlimited mock interviews + custom portfolio",
            "Full Growth Analytics + priority feature access",
        ],
        "limits": {
            "pdfs_per_month": 100,
            "ai_chats_per_day": 500,
            "quizzes_per_month": 100,
            "code_runs_per_day": 500,
            "project_reviews_per_month": 50,
            "roadmaps_total": -1,  # -1 = unlimited
            "resumes_total": -1,
            "mock_interviews_per_month": -1,
            "portfolio_custom_slug": True,
            "analytics_tier": "pro",
        },
        "sort_order": 3,
    },
]

_PLAN_BY_CODE = {p["code"]: p for p in DEFAULT_PLANS}


def seed_subscription_plans(db: Session) -> None:
    """Idempotently seed Free (₹0), Premium (₹99/mo), and Pro (₹199/mo) plans."""
    for p in DEFAULT_PLANS:
        existing = db.query(SubscriptionPlan).filter(SubscriptionPlan.code == p["code"]).first()
        if not existing:
            db.add(
                SubscriptionPlan(
                    code=p["code"],
                    name=p["name"],
                    price_inr=p["price_inr"],
                    currency=p["currency"],
                    billing_interval=p["billing_interval"],
                    description=p["description"],
                    features_json=p["features"],
                    limits_json=p["limits"],
                    is_active=True,
                    sort_order=p["sort_order"],
                )
            )
    db.commit()


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def get_plan_definition(db: Session, plan_code: str) -> dict[str, Any]:
    row = db.query(SubscriptionPlan).filter(SubscriptionPlan.code == plan_code).first()
    if row:
        return {
            "code": row.code,
            "name": row.name,
            "price_inr": row.price_inr,
            "currency": row.currency,
            "billing_interval": row.billing_interval,
            "description": row.description,
            "features": row.features_json or [],
            "limits": row.limits_json or {},
        }
    return _PLAN_BY_CODE.get(plan_code, _PLAN_BY_CODE["free"])


def get_effective_subscription(db: Session, user_id: str) -> tuple[UserSubscription | None, dict[str, Any]]:
    """
    Single source of truth for a student's active subscription & plan limits.
    - Automatically transitions expired active subscriptions to 'expired'.
    - Grants paid plan ONLY when status == 'active' AND period has not expired.
    - Cancelled subscriptions retain access until current_period_end if already paid, else downgrade immediately.
    """
    now = datetime.now(timezone.utc)
    sub = (
        db.query(UserSubscription)
        .filter(
            UserSubscription.user_id == user_id,
            UserSubscription.status.in_(["active", "cancelled"]),
        )
        .order_by(UserSubscription.updated_at.desc())
        .first()
    )

    if sub:
        period_end = _as_utc(sub.current_period_end)
        if period_end is not None and period_end <= now:
            if sub.status == "active":
                sub.status = "expired"
                db.commit()
            return sub, get_plan_definition(db, "free")
        if sub.status == "active" or (sub.status == "cancelled" and period_end is not None and period_end > now):
            return sub, get_plan_definition(db, sub.plan_code)

    return None, get_plan_definition(db, "free")


def _window_start(window: str) -> datetime:
    now = datetime.now(timezone.utc)
    if window == "day":
        return now - timedelta(hours=24)
    return now - timedelta(days=30)


def get_usage_summary(db: Session, user_id: str) -> dict[str, dict[str, Any]]:
    """Compute real database usage counts across all 7 StudentOS AI modules."""
    _sub, plan = get_effective_subscription(db, user_id)
    limits = plan.get("limits", {})
    day_start = _window_start("day")
    month_start = _window_start("month")

    pdfs_used = (
        db.query(func.count(Document.id))
        .filter(Document.user_id == user_id, Document.created_at >= month_start)
        .scalar()
        or 0
    )
    ai_chats_used = (
        db.query(func.count(UsageEvent.id))
        .filter(
            UsageEvent.user_id == user_id,
            UsageEvent.event_type.in_(["ollie_chat", "study_rag_chat", "ai_code_mentor", "mentor_chat"]),
            UsageEvent.created_at >= day_start,
        )
        .scalar()
        or 0
    )
    quizzes_used = (
        db.query(func.count(Quiz.id))
        .filter(Quiz.user_id == user_id, Quiz.created_at >= month_start)
        .scalar()
        or 0
    )
    code_runs_used = (
        db.query(func.count(UsageEvent.id))
        .filter(
            UsageEvent.user_id == user_id,
            UsageEvent.event_type == "code_run",
            UsageEvent.created_at >= day_start,
        )
        .scalar()
        or 0
    )
    project_reviews_used = (
        db.query(func.count(UsageEvent.id))
        .filter(
            UsageEvent.user_id == user_id,
            UsageEvent.event_type == "project_review",
            UsageEvent.created_at >= month_start,
        )
        .scalar()
        or 0
    )
    roadmaps_used = db.query(func.count(LearningRoadmap.id)).filter(LearningRoadmap.user_id == user_id).scalar() or 0
    resumes_used = db.query(func.count(Resume.id)).filter(Resume.user_id == user_id).scalar() or 0
    interviews_used = (
        db.query(func.count(UsageEvent.id))
        .filter(
            UsageEvent.user_id == user_id,
            UsageEvent.event_type == "mock_interview",
            UsageEvent.created_at >= month_start,
        )
        .scalar()
        or 0
    )

    return {
        "pdfs_per_month": {"used": pdfs_used, "limit": limits.get("pdfs_per_month", 2), "period": "month"},
        "ai_chats_per_day": {"used": ai_chats_used, "limit": limits.get("ai_chats_per_day", 10), "period": "day"},
        "quizzes_per_month": {"used": quizzes_used, "limit": limits.get("quizzes_per_month", 2), "period": "month"},
        "code_runs_per_day": {"used": code_runs_used, "limit": limits.get("code_runs_per_day", 15), "period": "day"},
        "project_reviews_per_month": {
            "used": project_reviews_used,
            "limit": limits.get("project_reviews_per_month", 1),
            "period": "month",
        },
        "roadmaps_total": {"used": roadmaps_used, "limit": limits.get("roadmaps_total", 1), "period": "total"},
        "resumes_total": {"used": resumes_used, "limit": limits.get("resumes_total", 1), "period": "total"},
        "mock_interviews_per_month": {
            "used": interviews_used,
            "limit": limits.get("mock_interviews_per_month", 2),
            "period": "month",
        },
    }


def enforce_entitlement(db: Session, user_id: str, limit_key: str, feature_label: str) -> dict[str, Any]:
    """
    Centralized entitlement check across all 7 StudentOS AI modules.
    Raises HTTP 402 Payment Required when the user reaches their plan quota.
    """
    _sub, plan = get_effective_subscription(db, user_id)
    usage = get_usage_summary(db, user_id)
    entry = usage.get(limit_key)
    if entry is None:
        return plan
    limit = entry["limit"]
    used = entry["used"]
    if limit != -1 and used >= limit:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=(
                f"{feature_label} limit reached for your {plan['name']} plan ({used}/{limit} per {entry['period']}). "
                f"Upgrade on the Pricing page to continue."
            ),
        )
    return plan


def require_boolean_entitlement(db: Session, user_id: str, flag_key: str, feature_label: str) -> None:
    _sub, plan = get_effective_subscription(db, user_id)
    if not bool(plan.get("limits", {}).get(flag_key, False)):
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=f"{feature_label} requires a Premium (₹99/mo) or Pro (₹199/mo) subscription.",
        )
