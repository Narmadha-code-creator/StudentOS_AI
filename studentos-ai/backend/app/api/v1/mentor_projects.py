from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import (
    AuthenticatedUser,
    check_rate_limit,
    get_current_user,
    sanitize_filename,
    validate_upload_extension,
)
from app.integrations.ai.adapter import IntegrationNotConfiguredError, ai_adapter
from app.integrations.storage.adapter import storage_adapter
from app.models.mentor_projects import (
    AssessmentAttempt,
    LearningRoadmap,
    MentorConversation,
    ProjectFile,
    ProjectReview,
    ProjectReviewItem,
    RoadmapProgress,
    RoadmapTask,
    SkillAssessment,
    StudentProject,
    StudentSkill,
)
from app.models.shared import UsageEvent
from app.services.activity import log_activity, unlock_achievement
from app.services.entitlements import enforce_entitlement

router = APIRouter(tags=["Skill Mentor & Project Evaluator"])


class AssessmentSubmitRequest(BaseModel):
    assessment_id: str
    answers: dict[str, int]  # question_id -> selected option index


class RoadmapGenerateRequest(BaseModel):
    target_role: str = Field(..., min_length=2, max_length=160)
    weekly_hours: int = Field(default=8, ge=2, le=50)
    focus_areas: list[str] = Field(default_factory=list)


class RoadmapTaskPatch(BaseModel):
    is_completed: bool


class MentorChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)


class ProjectCreateRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    description: str = Field(..., min_length=10, max_length=4000)
    objectives: Optional[str] = Field(None, max_length=2000)
    tech_stack: list[str] = Field(default_factory=list)
    github_url: Optional[str] = Field(None, max_length=500)
    demo_url: Optional[str] = Field(None, max_length=500)


# --- Skill Mentor ---
@router.get("/skills/assessments")
def list_skill_assessments(db: Session = Depends(get_db)):
    rows = db.query(SkillAssessment).filter(SkillAssessment.is_published.is_(True)).all()
    return [
        {
            "id": a.id,
            "category_slug": a.category_slug,
            "title": a.title,
            "description": a.description,
            "difficulty": a.difficulty,
            "questions": [
                {
                    "id": q.id,
                    "prompt": q.prompt,
                    "options": q.options,
                    "skill_tag": q.skill_tag,
                }
                for q in a.questions
            ],
        }
        for a in rows
    ]


@router.post("/skills/assessments")
def submit_skill_assessment(
    payload: AssessmentSubmitRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assessment = db.query(SkillAssessment).filter(SkillAssessment.id == payload.assessment_id).first()
    if not assessment:
        raise HTTPException(status_code=404, detail="Assessment not found.")

    correct = 0
    total = len(assessment.questions)
    tag_stats: dict[str, list[int]] = {}
    review = []

    for q in assessment.questions:
        chosen = payload.answers.get(q.id)
        ok = chosen == q.correct_index
        if ok:
            correct += 1
        entry = tag_stats.setdefault(q.skill_tag, [0, 0])
        entry[1] += 1
        if ok:
            entry[0] += 1
        review.append({
            "question_id": q.id,
            "prompt": q.prompt,
            "skill_tag": q.skill_tag,
            "selected_index": chosen,
            "correct_index": q.correct_index,
            "is_correct": ok,
            "explanation": q.explanation,
        })

    breakdown = {}
    strengths = []
    weaknesses = []
    for tag, (c, t) in tag_stats.items():
        pct = round((c / t) * 100.0, 1) if t else 0.0
        breakdown[tag] = pct
        if pct >= 70:
            strengths.append(tag)
        else:
            weaknesses.append(tag)
        existing_skill = (
            db.query(StudentSkill)
            .filter(StudentSkill.user_id == user.id, StudentSkill.skill_name == tag)
            .first()
        )
        if existing_skill:
            existing_skill.proficiency = round((existing_skill.proficiency + pct) / 2.0, 1)
        else:
            db.add(
                StudentSkill(
                    user_id=user.id,
                    category_slug=assessment.category_slug,
                    skill_name=tag,
                    proficiency=pct,
                )
            )

    score_pct = round((correct / total) * 100.0, 1) if total else 0.0
    attempt = AssessmentAttempt(
        user_id=user.id,
        assessment_id=assessment.id,
        score_percent=score_pct,
        breakdown=breakdown,
        strengths=strengths,
        weaknesses=weaknesses,
    )
    db.add(attempt)
    log_activity(db, user.id, "skill-mentor", "skill_assessment", duration_minutes=10, points=30)
    db.commit()

    return {
        "attempt_id": attempt.id,
        "score_percent": score_pct,
        "correct": correct,
        "total": total,
        "breakdown": breakdown,
        "strengths": strengths,
        "weaknesses": weaknesses,
        "review": review,
    }


@router.get("/skills/profile")
def get_skill_profile(
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    skills = db.query(StudentSkill).filter(StudentSkill.user_id == user.id).all()
    attempts = (
        db.query(AssessmentAttempt)
        .filter(AssessmentAttempt.user_id == user.id)
        .order_by(AssessmentAttempt.submitted_at.desc())
        .limit(10)
        .all()
    )
    return {
        "skills": [
            {"id": s.id, "category_slug": s.category_slug, "skill_name": s.skill_name, "proficiency": s.proficiency}
            for s in skills
        ],
        "strengths": [s.skill_name for s in skills if s.proficiency >= 70],
        "weaknesses": [s.skill_name for s in skills if s.proficiency < 70],
        "recent_attempts": [
            {
                "id": a.id,
                "score_percent": a.score_percent,
                "breakdown": a.breakdown,
                "submitted_at": a.submitted_at.isoformat() if a.submitted_at else None,
            }
            for a in attempts
        ],
    }


@router.get("/roadmaps")
def list_roadmaps(
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    maps = (
        db.query(LearningRoadmap)
        .filter(LearningRoadmap.user_id == user.id)
        .order_by(LearningRoadmap.created_at.desc())
        .all()
    )
    result = []
    for rm in maps:
        tasks = sorted(rm.tasks, key=lambda t: (t.week_number, t.title))
        done = sum(1 for t in tasks if t.is_completed)
        pct = round((done / len(tasks)) * 100.0, 1) if tasks else 0.0
        result.append({
            "id": rm.id,
            "title": rm.title,
            "target_role": rm.target_role,
            "weekly_hours": rm.weekly_hours,
            "completion_percent": pct,
            "created_at": rm.created_at.isoformat() if rm.created_at else None,
            "tasks": [
                {
                    "id": t.id,
                    "week_number": t.week_number,
                    "title": t.title,
                    "description": t.description,
                    "category": t.category,
                    "is_completed": t.is_completed,
                }
                for t in tasks
            ],
        })
    return result


@router.post("/roadmaps/generate", status_code=status.HTTP_201_CREATED)
async def generate_roadmap(
    payload: RoadmapGenerateRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    skills = db.query(StudentSkill).filter(StudentSkill.user_id == user.id).all()
    enforce_entitlement(db, user.id, "roadmaps_total", "Learning roadmap")
    weak_areas = [s.skill_name for s in skills if s.proficiency < 70]
    focus = payload.focus_areas or weak_areas or ["DSA & Complexity", "Databases & SQL", "Web & APIs", "System Design"]

    generated_tasks: list[dict] = []
    used_ai = False
    if ai_adapter.is_configured:
        prompt = (
            f"Create a 4-week study roadmap for a college student targeting '{payload.target_role}' "
            f"with {payload.weekly_hours} hrs/week. Focus areas: {', '.join(focus)}.\n"
            'Return JSON: {"title": "...", "tasks": [{"week_number": 1, "title": "...", "description": "...", "category": "..."}]}.'
        )
        try:
            data = await ai_adapter.chat_json(prompt, system_prompt="You are Ollie, an academic career mentor.")
            generated_tasks = data.get("tasks") or []
            title = data.get("title") or f"4-Week {payload.target_role} Roadmap"
            used_ai = True
        except Exception:
            generated_tasks = []

    if not generated_tasks:
        # Honest deterministic starter roadmap derived strictly from the student's recorded weak skills
        title = f"4-Week {payload.target_role} Plan (Rule-Based)"
        for week_idx in range(1, 5):
            area = focus[(week_idx - 1) % len(focus)]
            generated_tasks.extend([
                {
                    "week_number": week_idx,
                    "title": f"Study core concepts: {area}",
                    "description": f"Review notes and complete 1 lesson focused on {area}.",
                    "category": area.lower().replace(" ", "-")[:40],
                },
                {
                    "week_number": week_idx,
                    "title": f"Practice & mini-output: {area}",
                    "description": f"Solve 2 practice questions or build a small example demonstrating {area}.",
                    "category": "practice",
                },
            ])

    rm = LearningRoadmap(
        user_id=user.id,
        title=title,
        target_role=payload.target_role,
        weekly_hours=payload.weekly_hours,
    )
    db.add(rm)
    db.flush()

    for t in generated_tasks[:16]:
        db.add(
            RoadmapTask(
                roadmap_id=rm.id,
                user_id=user.id,
                week_number=int(t.get("week_number", 1)),
                title=str(t.get("title", "Study task"))[:200],
                description=str(t.get("description", "")),
                category=str(t.get("category", "general"))[:64],
            )
        )
    db.add(RoadmapProgress(user_id=user.id, roadmap_id=rm.id, completion_percent=0.0))
    log_activity(db, user.id, "skill-mentor", "roadmap_created", duration_minutes=5, points=20)
    db.commit()
    db.refresh(rm)
    return {"id": rm.id, "title": rm.title, "used_ai": used_ai, "task_count": len(rm.tasks)}


@router.patch("/roadmaps/tasks/{task_id}")
def toggle_roadmap_task(
    task_id: str,
    payload: RoadmapTaskPatch,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = db.query(RoadmapTask).filter(RoadmapTask.id == task_id, RoadmapTask.user_id == user.id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Roadmap task not found.")
    task.is_completed = payload.is_completed
    task.completed_at = datetime.now(timezone.utc) if payload.is_completed else None
    all_tasks = db.query(RoadmapTask).filter(RoadmapTask.roadmap_id == task.roadmap_id).all()
    pct = round((sum(1 for t in all_tasks if t.is_completed) / len(all_tasks)) * 100.0, 1) if all_tasks else 0.0
    prog = db.query(RoadmapProgress).filter(RoadmapProgress.roadmap_id == task.roadmap_id).first()
    if prog:
        prog.completion_percent = pct
    if payload.is_completed:
        log_activity(db, user.id, "skill-mentor", "roadmap_task_done", duration_minutes=15, points=15)
    db.commit()
    return {"id": task.id, "is_completed": task.is_completed, "roadmap_completion_percent": pct}


@router.post("/mentor/chat")
async def mentor_chat(
    payload: MentorChatRequest,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    check_rate_limit(request, scope="mentor_chat", limit_per_minute=20)
    enforce_entitlement(db, user.id, "ai_chats_per_day", "AI Skill Mentor chat")
    if not ai_adapter.is_configured:
        raise HTTPException(
            status_code=503,
            detail="AI Skill Mentor is not configured. Set AI_PROVIDER and AI_PROVIDER_API_KEY in backend/.env.",
        )

    skills = db.query(StudentSkill).filter(StudentSkill.user_id == user.id).all()
    skill_summary = ", ".join(f"{s.skill_name}: {s.proficiency}%" for s in skills) or "No assessments taken yet"
    db.add(MentorConversation(user_id=user.id, role="user", content=payload.message))
    try:
        reply = await ai_adapter.chat(
            messages=[{"role": "user", "content": payload.message}],
            system_prompt=(
                f"You are Ollie, StudentOS AI Skill Mentor. Student's real skill scores: {skill_summary}. "
                "Give actionable, honest, encouraging guidance."
            ),
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"AI provider error: {exc}") from exc
    db.add(MentorConversation(user_id=user.id, role="assistant", content=reply))
    db.add(UsageEvent(user_id=user.id, event_type="mentor_chat", provider=ai_adapter.settings.ai_provider))
    db.commit()
    return {"reply": reply}


# --- Project Evaluator ---
@router.post("/projects", status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreateRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = StudentProject(
        user_id=user.id,
        title=payload.title,
        description=payload.description,
        objectives=payload.objectives,
        tech_stack=payload.tech_stack,
        github_url=payload.github_url,
        demo_url=payload.demo_url,
        status="submitted",
    )
    db.add(project)
    log_activity(db, user.id, "project-evaluator", "project_created", duration_minutes=10, points=25)
    unlock_achievement(db, user.id, "first_project", "Builder Mindset", "Added your first project to Project Evaluator!")
    db.commit()
    db.refresh(project)
    return _serialize_project(project)


def _serialize_project(p: StudentProject) -> dict:
    latest = sorted(p.reviews, key=lambda r: r.created_at, reverse=True)[0] if p.reviews else None
    return {
        "id": p.id,
        "title": p.title,
        "description": p.description,
        "objectives": p.objectives,
        "tech_stack": p.tech_stack or [],
        "github_url": p.github_url,
        "demo_url": p.demo_url,
        "status": p.status,
        "file_count": len(p.files),
        "latest_score": latest.overall_score if latest else None,
        "created_at": p.created_at.isoformat() if p.created_at else None,
    }


@router.get("/projects")
def list_projects(
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(StudentProject)
        .filter(StudentProject.user_id == user.id)
        .order_by(StudentProject.created_at.desc())
        .all()
    )
    return [_serialize_project(p) for p in rows]


@router.get("/projects/{project_id}")
def get_project(
    project_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    p = db.query(StudentProject).filter(StudentProject.id == project_id, StudentProject.user_id == user.id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Project not found.")
    data = _serialize_project(p)
    data["files"] = [
        {"id": f.id, "filename": f.filename, "file_size_bytes": f.file_size_bytes}
        for f in p.files
    ]
    return data


@router.post("/projects/{project_id}/files")
async def upload_project_file(
    project_id: str,
    file: UploadFile = File(...),
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    p = db.query(StudentProject).filter(StudentProject.id == project_id, StudentProject.user_id == user.id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Project not found.")
    settings = get_settings()
    safe_name = sanitize_filename(file.filename or "artifact.txt")
    ext = validate_upload_extension(safe_name)
    content = await file.read()
    if len(content) > settings.max_upload_size_mb * 1024 * 1024:
        raise HTTPException(status_code=413, detail="File too large.")
    obj_path = storage_adapter.build_object_path(user.id, ext)
    try:
        await storage_adapter.upload("project-files", obj_path, content, file.content_type or "application/octet-stream")
    except IntegrationNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    pf = ProjectFile(project_id=p.id, user_id=user.id, filename=safe_name, storage_path=obj_path, file_size_bytes=len(content))
    db.add(pf)
    db.commit()
    db.refresh(pf)
    return {"id": pf.id, "filename": pf.filename, "file_size_bytes": pf.file_size_bytes}


@router.post("/projects/{project_id}/review")
async def review_project(
    project_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    p = db.query(StudentProject).filter(StudentProject.id == project_id, StudentProject.user_id == user.id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Project not found.")
    enforce_entitlement(db, user.id, "project_reviews_per_month", "AI Project evaluation")
    if not ai_adapter.is_configured:
        raise HTTPException(
            status_code=503,
            detail="AI Project Evaluator is not configured. Set AI_PROVIDER and AI_PROVIDER_API_KEY in backend/.env.",
        )

    github_note = (
        "GitHub URL was provided, but StudentOS AI did NOT fetch private repository contents automatically. Evaluation is based on the submitted description, objectives, and tech stack."
        if p.github_url
        else "No GitHub URL provided; evaluation is based solely on submitted project metadata."
    )
    prompt = (
        f"Evaluate this student software project fairly across 8 criteria (0-10 each): "
        f"Problem Definition, Architecture, Code Quality, Documentation, Security, Scalability, Innovation, Presentation.\n"
        f"Title: {p.title}\nDescription: {p.description}\nObjectives: {p.objectives or 'N/A'}\n"
        f"Tech Stack: {', '.join(p.tech_stack or [])}\nNOTE: {github_note}\n"
        'Return JSON: {"overall_score": 7.5, "summary": "...", "strengths": [], "weaknesses": [], '
        '"improvements": [], "viva_questions": [], "interview_questions": [], "suggested_architecture": "...", '
        '"criteria": [{"criterion": "Problem Definition", "score": 8, "feedback": "..."}]}.'
    )
    try:
        result = await ai_adapter.chat_json(prompt, system_prompt="You are a senior software architect evaluating a college capstone project.")
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Project evaluation failed: {exc}") from exc

    rev = ProjectReview(
        project_id=p.id,
        user_id=user.id,
        overall_score=float(result.get("overall_score", 0.0)),
        summary=str(result.get("summary", "")),
        strengths=result.get("strengths") or [],
        weaknesses=result.get("weaknesses") or [],
        improvements=result.get("improvements") or [],
        viva_questions=result.get("viva_questions") or [],
        interview_questions=result.get("interview_questions") or [],
        suggested_architecture=result.get("suggested_architecture"),
        github_access_note=github_note,
        ai_provider=ai_adapter.settings.ai_provider,
    )
    db.add(rev)
    db.flush()
    for item in result.get("criteria") or []:
        db.add(
            ProjectReviewItem(
                review_id=rev.id,
                criterion=str(item.get("criterion", "General")),
                score=float(item.get("score", 0.0)),
                feedback=str(item.get("feedback", "")),
            )
        )
    p.status = "reviewed"
    db.add(UsageEvent(user_id=user.id, event_type="project_review", provider=ai_adapter.settings.ai_provider))
    log_activity(db, user.id, "project-evaluator", "project_reviewed", duration_minutes=10, points=35)
    db.commit()
    return _serialize_review(rev)


def _serialize_review(rev: ProjectReview) -> dict:
    return {
        "id": rev.id,
        "project_id": rev.project_id,
        "overall_score": rev.overall_score,
        "summary": rev.summary,
        "strengths": rev.strengths or [],
        "weaknesses": rev.weaknesses or [],
        "improvements": rev.improvements or [],
        "viva_questions": rev.viva_questions or [],
        "interview_questions": rev.interview_questions or [],
        "suggested_architecture": rev.suggested_architecture,
        "github_access_note": rev.github_access_note,
        "ai_provider": rev.ai_provider,
        "items": [{"criterion": i.criterion, "score": i.score, "feedback": i.feedback} for i in rev.items],
        "created_at": rev.created_at.isoformat() if rev.created_at else None,
    }


@router.get("/projects/{project_id}/report")
def get_project_report(
    project_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    p = db.query(StudentProject).filter(StudentProject.id == project_id, StudentProject.user_id == user.id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Project not found.")
    rev = (
        db.query(ProjectReview)
        .filter(ProjectReview.project_id == p.id, ProjectReview.user_id == user.id)
        .order_by(ProjectReview.created_at.desc())
        .first()
    )
    if not rev:
        return {"project_id": p.id, "report": None}
    return {"project_id": p.id, "report": _serialize_review(rev)}
