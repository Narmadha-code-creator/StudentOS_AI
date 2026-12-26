from __future__ import annotations

import re
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import AuthenticatedUser, get_current_user
from app.integrations.ai.adapter import ai_adapter
from app.models.career_portfolio import (
    AptitudeAttempt,
    AptitudeCategory,
    AptitudeQuestion,
    InternshipListing,
    InterviewQuestion,
    MockInterview,
    Portfolio,
    PortfolioCertificate,
    PortfolioExperience,
    PortfolioProject,
    PortfolioSkill,
    Resume,
    SavedInternship,
)
from app.models.shared import StudentProfile, UsageEvent
from app.services.activity import ensure_student_profile, log_activity, unlock_achievement
from app.services.entitlements import enforce_entitlement, require_boolean_entitlement

router = APIRouter(tags=["Career Launchpad & Portfolio"])


class AptitudeSubmitRequest(BaseModel):
    category_slug: str = "all"
    answers: dict[str, int]
    time_taken_seconds: int = Field(default=0, ge=0)


class MockInterviewCreate(BaseModel):
    interview_type: str = Field(default="technical", pattern="^(hr|technical|programming)$")
    target_role: str = Field(default="Software Engineer", max_length=160)


class MockInterviewRespond(BaseModel):
    answer: str = Field(..., min_length=2, max_length=4000)


class ResumeCreateRequest(BaseModel):
    title: str = Field(default="My Resume", max_length=200)
    contact_json: dict = Field(default_factory=dict)
    summary: Optional[str] = Field(None, max_length=2000)
    education_json: list[dict] = Field(default_factory=list)
    skills_json: list[str] = Field(default_factory=list)
    projects_json: list[dict] = Field(default_factory=list)
    internships_json: list[dict] = Field(default_factory=list)
    certifications_json: list[dict] = Field(default_factory=list)
    achievements_json: list[str] = Field(default_factory=list)


class PortfolioUpdateRequest(BaseModel):
    slug: Optional[str] = Field(None, min_length=3, max_length=80)
    headline: Optional[str] = Field(None, max_length=220)
    about: Optional[str] = Field(None, max_length=3000)
    education_json: Optional[list[dict]] = None
    github_url: Optional[str] = Field(None, max_length=500)
    linkedin_url: Optional[str] = Field(None, max_length=500)
    resume_url: Optional[str] = Field(None, max_length=500)
    is_public: Optional[bool] = None
    visible_sections: Optional[dict] = None


class PortfolioProjectCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    description: str = Field(default="", max_length=2000)
    tech_stack: list[str] = Field(default_factory=list)
    repo_url: Optional[str] = Field(None, max_length=500)
    live_url: Optional[str] = Field(None, max_length=500)


class PortfolioCertificateCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    issuer: str = Field(..., min_length=2, max_length=160)
    issued_date: Optional[str] = Field(None, max_length=32)
    credential_url: Optional[str] = Field(None, max_length=500)


# --- Career Launchpad ---
@router.get("/aptitude/questions")
def get_aptitude_questions(category: Optional[str] = None, db: Session = Depends(get_db)):
    cats = db.query(AptitudeCategory).all()
    q = db.query(AptitudeQuestion)
    if category and category != "all":
        q = q.filter(AptitudeQuestion.category_slug == category.lower())
    questions = q.all()
    return {
        "categories": [{"slug": c.slug, "name": c.name, "description": c.description} for c in cats],
        "questions": [
            {
                "id": item.id,
                "category_slug": item.category_slug,
                "difficulty": item.difficulty,
                "prompt": item.prompt,
                "options": item.options,
            }
            for item in questions
        ],
    }


@router.post("/aptitude/submit")
def submit_aptitude(
    payload: AptitudeSubmitRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q_ids = list(payload.answers.keys())
    questions = db.query(AptitudeQuestion).filter(AptitudeQuestion.id.in_(q_ids)).all() if q_ids else []
    if not questions:
        raise HTTPException(status_code=400, detail="No valid aptitude answers submitted.")

    score = 0
    details = []
    for q in questions:
        selected = payload.answers.get(q.id)
        ok = selected == q.correct_index
        if ok:
            score += 1
        details.append({
            "question_id": q.id,
            "prompt": q.prompt,
            "selected_index": selected,
            "correct_index": q.correct_index,
            "is_correct": ok,
            "explanation": q.explanation,
        })
    total = len(questions)
    pct = round((score / total) * 100.0, 1)
    attempt = AptitudeAttempt(
        user_id=user.id,
        category_slug=payload.category_slug,
        score=score,
        total_questions=total,
        percentage=pct,
        time_taken_seconds=payload.time_taken_seconds,
        details=details,
    )
    db.add(attempt)
    log_activity(db, user.id, "career-launchpad", "aptitude_completed", duration_minutes=10, points=25)
    db.commit()
    return {
        "attempt_id": attempt.id,
        "score": score,
        "total_questions": total,
        "percentage": pct,
        "details": details,
    }


@router.get("/aptitude/history")
def get_aptitude_history(
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(AptitudeAttempt)
        .filter(AptitudeAttempt.user_id == user.id)
        .order_by(AptitudeAttempt.submitted_at.desc())
        .limit(25)
        .all()
    )
    return [
        {
            "id": a.id,
            "category_slug": a.category_slug,
            "score": a.score,
            "total_questions": a.total_questions,
            "percentage": a.percentage,
            "time_taken_seconds": a.time_taken_seconds,
            "submitted_at": a.submitted_at.isoformat() if a.submitted_at else None,
        }
        for a in rows
    ]


@router.get("/interviews/questions")
def list_interview_questions(category: Optional[str] = None, db: Session = Depends(get_db)):
    q = db.query(InterviewQuestion)
    if category:
        q = q.filter(InterviewQuestion.category == category.lower())
    return [
        {
            "id": i.id,
            "category": i.category,
            "role": i.role,
            "difficulty": i.difficulty,
            "prompt": i.prompt,
            "guidance": i.guidance,
        }
        for i in q.all()
    ]


@router.post("/interviews/mock", status_code=status.HTTP_201_CREATED)
def start_mock_interview(
    payload: MockInterviewCreate,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(InterviewQuestion).filter(InterviewQuestion.category == payload.interview_type).first()
    opening = (
        q.prompt
        if q
        else f"Introduce yourself and explain why you are excited about a {payload.target_role} role."
    )
    mi = MockInterview(
        user_id=user.id,
        interview_type=payload.interview_type,
        target_role=payload.target_role,
        status="in_progress",
        transcript=[{"role": "interviewer", "content": opening}],
    )
    enforce_entitlement(db, user.id, "mock_interviews_per_month", "Mock interview")
    db.add(mi)
    db.add(UsageEvent(user_id=user.id, event_type="mock_interview", provider="studentos"))
    db.commit()
    db.refresh(mi)
    return {
        "id": mi.id,
        "interview_type": mi.interview_type,
        "target_role": mi.target_role,
        "status": mi.status,
        "transcript": mi.transcript,
    }


@router.post("/interviews/{interview_id}/respond")
async def respond_mock_interview(
    interview_id: str,
    payload: MockInterviewRespond,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    mi = db.query(MockInterview).filter(MockInterview.id == interview_id, MockInterview.user_id == user.id).first()
    if not mi:
        raise HTTPException(status_code=404, detail="Mock interview not found.")

    transcript = list(mi.transcript or [])
    transcript.append({"role": "student", "content": payload.answer})

    if ai_adapter.is_configured:
        prompt = (
            f"You are conducting a {mi.interview_type} mock interview for {mi.target_role}.\n"
            f"Last student answer: {payload.answer}\n"
            "Provide brief constructive feedback (2-3 sentences) and ask one relevant follow-up question."
        )
        try:
            reply = await ai_adapter.chat(messages=[{"role": "user", "content": prompt}], max_tokens=400)
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"AI interviewer error: {exc}") from exc
    else:
        reply = (
            "Your answer has been saved! AI feedback is currently unavailable because AI_PROVIDER is not configured "
            "in backend/.env. Tip: ensure you explain context, actions you took, and measurable results."
        )

    transcript.append({"role": "interviewer", "content": reply})
    mi.transcript = transcript
    log_activity(db, user.id, "career-launchpad", "mock_interview_turn", duration_minutes=5, points=15)
    db.commit()
    return {"id": mi.id, "transcript": transcript, "ai_configured": ai_adapter.is_configured}


@router.get("/internships")
def list_internships(
    q: Optional[str] = None,
    work_mode: Optional[str] = None,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Returns only admin-verified internship listings. Never invents active vacancies."""
    query = db.query(InternshipListing).filter(InternshipListing.is_verified.is_(True))
    if work_mode:
        query = query.filter(InternshipListing.work_mode == work_mode.lower())
    rows = query.order_by(InternshipListing.last_verified_date.desc()).all()
    if q:
        ql = q.lower()
        rows = [r for r in rows if ql in r.company.lower() or ql in r.role.lower() or ql in r.location.lower()]
    saved_ids = {s.internship_id for s in db.query(SavedInternship).filter(SavedInternship.user_id == user.id).all()}
    return {
        "listings": [
            {
                "id": r.id,
                "company": r.company,
                "role": r.role,
                "location": r.location,
                "work_mode": r.work_mode,
                "eligibility": r.eligibility,
                "stipend": r.stipend,
                "deadline": r.deadline,
                "source_url": r.source_url,
                "last_verified_date": r.last_verified_date,
                "is_saved": r.id in saved_ids,
            }
            for r in rows
        ],
        "note": "Only admin-verified real opportunities appear here. No fabricated listings are seeded.",
    }


@router.post("/internships/{internship_id}/save")
def toggle_save_internship(
    internship_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    listing = db.query(InternshipListing).filter(InternshipListing.id == internship_id).first()
    if not listing:
        raise HTTPException(status_code=404, detail="Internship listing not found.")
    existing = (
        db.query(SavedInternship)
        .filter(SavedInternship.user_id == user.id, SavedInternship.internship_id == internship_id)
        .first()
    )
    if existing:
        db.delete(existing)
        db.commit()
        return {"saved": False}
    db.add(SavedInternship(user_id=user.id, internship_id=internship_id))
    db.commit()
    return {"saved": True}


@router.post("/resumes", status_code=status.HTTP_201_CREATED)
def create_or_update_resume(
    payload: ResumeCreateRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    enforce_entitlement(db, user.id, "resumes_total", "Resume")
    resume = Resume(user_id=user.id, **payload.model_dump())
    db.add(resume)
    log_activity(db, user.id, "career-launchpad", "resume_created", duration_minutes=15, points=25)
    db.commit()
    db.refresh(resume)
    return {"id": resume.id, **payload.model_dump()}


@router.get("/resumes")
def list_resumes(
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = db.query(Resume).filter(Resume.user_id == user.id).order_by(Resume.updated_at.desc()).all()
    return [
        {
            "id": r.id,
            "title": r.title,
            "contact_json": r.contact_json,
            "summary": r.summary,
            "education_json": r.education_json,
            "skills_json": r.skills_json,
            "projects_json": r.projects_json,
            "internships_json": r.internships_json,
            "certifications_json": r.certifications_json,
            "achievements_json": r.achievements_json,
            "updated_at": r.updated_at.isoformat() if r.updated_at else None,
        }
        for r in rows
    ]


# --- Portfolio ---
def _get_or_create_portfolio(db: Session, user: AuthenticatedUser) -> Portfolio:
    ensure_student_profile(db, user)
    p = db.query(Portfolio).filter(Portfolio.user_id == user.id).first()
    if not p:
        base = re.sub(r"[^a-z0-9]+", "-", user.full_name.lower()).strip("-") or "student"
        p = Portfolio(user_id=user.id, slug=f"{base}-{user.id[:6]}", is_public=False)
        db.add(p)
        db.commit()
        db.refresh(p)
    return p


def _serialize_portfolio(p: Portfolio, profile: Optional[StudentProfile], public_view: bool = False) -> dict:
    sections = p.visible_sections or {}
    show = lambda k: (not public_view) or bool(sections.get(k, True))
    return {
        "slug": p.slug,
        "full_name": profile.full_name if profile else "Student",
        "college": profile.college if profile else None,
        "degree": profile.degree if profile else None,
        "headline": p.headline,
        "about": p.about if show("about") else None,
        "education": (p.education_json or []) if show("education") else [],
        "github_url": p.github_url,
        "linkedin_url": p.linkedin_url,
        "resume_url": p.resume_url,
        "is_public": p.is_public,
        "visible_sections": sections,
        "skills": ([{"id": s.id, "name": s.name, "level": s.level} for s in p.skills] if show("skills") else []),
        "projects": (
            [
                {
                    "id": pr.id,
                    "title": pr.title,
                    "description": pr.description,
                    "tech_stack": pr.tech_stack or [],
                    "repo_url": pr.repo_url,
                    "live_url": pr.live_url,
                }
                for pr in p.projects
                if (not public_view or pr.is_visible)
            ]
            if show("projects")
            else []
        ),
        "certificates": (
            [
                {
                    "id": c.id,
                    "title": c.title,
                    "issuer": c.issuer,
                    "issued_date": c.issued_date,
                    "credential_url": c.credential_url,
                }
                for c in p.certificates
                if (not public_view or c.is_visible)
            ]
            if show("certificates")
            else []
        ),
        "experiences": (
            [
                {
                    "id": e.id,
                    "role": e.role,
                    "organization": e.organization,
                    "duration": e.duration,
                    "description": e.description,
                }
                for e in p.experiences
                if (not public_view or e.is_visible)
            ]
            if show("experience")
            else []
        ),
    }


@router.get("/portfolio")
def get_my_portfolio(
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    p = _get_or_create_portfolio(db, user)
    profile = db.query(StudentProfile).filter(StudentProfile.user_id == user.id).first()
    return _serialize_portfolio(p, profile, public_view=False)


@router.put("/portfolio")
def update_my_portfolio(
    payload: PortfolioUpdateRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    p = _get_or_create_portfolio(db, user)
    data = payload.model_dump(exclude_unset=True)
    if "slug" in data and data["slug"]:
        clean_slug = re.sub(r"[^a-z0-9-]+", "-", data["slug"].lower()).strip("-")
        if clean_slug != p.slug:
            require_boolean_entitlement(db, user.id, "portfolio_custom_slug", "Custom portfolio URL slug")
        conflict = db.query(Portfolio).filter(Portfolio.slug == clean_slug, Portfolio.id != p.id).first()
        if conflict:
            raise HTTPException(status_code=409, detail="That portfolio URL slug is already taken.")
        p.slug = clean_slug
        del data["slug"]
    for k, v in data.items():
        setattr(p, k, v)
    if payload.is_public:
        unlock_achievement(db, user.id, "portfolio_live", "Showcase Ready", "Published your StudentOS AI portfolio!")
    db.commit()
    db.refresh(p)
    profile = db.query(StudentProfile).filter(StudentProfile.user_id == user.id).first()
    return _serialize_portfolio(p, profile, public_view=False)


@router.post("/portfolio/projects", status_code=status.HTTP_201_CREATED)
def add_portfolio_project(
    payload: PortfolioProjectCreate,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    p = _get_or_create_portfolio(db, user)
    item = PortfolioProject(portfolio_id=p.id, user_id=user.id, **payload.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return {"id": item.id, **payload.model_dump()}


@router.post("/portfolio/certificates", status_code=status.HTTP_201_CREATED)
def add_portfolio_certificate(
    payload: PortfolioCertificateCreate,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    p = _get_or_create_portfolio(db, user)
    item = PortfolioCertificate(portfolio_id=p.id, user_id=user.id, **payload.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return {"id": item.id, **payload.model_dump()}


@router.get("/public/portfolio/{slug}")
def get_public_portfolio(slug: str, db: Session = Depends(get_db)):
    p = db.query(Portfolio).filter(Portfolio.slug == slug.lower()).first()
    if not p or not p.is_public:
        raise HTTPException(status_code=404, detail="Public portfolio not found.")
    profile = db.query(StudentProfile).filter(StudentProfile.user_id == p.user_id).first()
    return _serialize_portfolio(p, profile, public_view=True)
