from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import AuthenticatedUser, check_rate_limit, get_current_user
from app.integrations.ai.adapter import IntegrationNotConfiguredError, ai_adapter
from app.integrations.compiler.adapter import compiler_adapter
from app.models.codelab import (
    AICodeReview,
    CodeSubmission,
    CodingAttempt,
    CodingProblem,
    CodingStreak,
    Course,
    Lesson,
    ProgrammingLanguage,
    StudentCourseProgress,
    TestCase,
)
from app.models.shared import UsageEvent
from app.services.activity import log_activity, unlock_achievement, update_coding_streak
from app.services.entitlements import enforce_entitlement

router = APIRouter(tags=["CodeLab"])


class CodeRunRequest(BaseModel):
    language: str = Field(..., min_length=1, max_length=32)
    code: str = Field(..., min_length=1, max_length=65000)
    stdin: str = Field(default="", max_length=16000)


class CodeSubmitRequest(BaseModel):
    problem_id: str
    language: str = Field(..., min_length=1, max_length=32)
    code: str = Field(..., min_length=1, max_length=65000)


class AIDebugRequest(BaseModel):
    language: str = Field(..., min_length=1, max_length=32)
    code: str = Field(..., min_length=1, max_length=30000)
    error_output: str = Field(default="", max_length=8000)
    mode: str = Field(default="debug", pattern="^(explain|debug|hint|optimize|complexity|convert)$")
    target_language: Optional[str] = Field(None, max_length=32)


@router.get("/languages")
def list_languages(db: Session = Depends(get_db)):
    rows = db.query(ProgrammingLanguage).filter(ProgrammingLanguage.is_active.is_(True)).all()
    return {
        "compiler": compiler_adapter.status(),
        "languages": [
            {
                "slug": l.slug,
                "name": l.name,
                "compiler_id": l.compiler_id,
                "starter_code": l.starter_code,
                "supports_remote_run": l.supports_remote_run,
            }
            for l in rows
        ],
    }


@router.get("/courses")
def list_courses(
    language: Optional[str] = None,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Course).filter(Course.is_published.is_(True))
    if language:
        q = q.filter(Course.language_slug == language.lower())
    courses = q.all()
    completed_ids = {
        r.lesson_id
        for r in db.query(StudentCourseProgress)
        .filter(StudentCourseProgress.user_id == user.id, StudentCourseProgress.completed.is_(True))
        .all()
    }
    result = []
    for c in courses:
        all_lessons = [l for m in c.modules for l in m.lessons]
        done = sum(1 for l in all_lessons if l.id in completed_ids)
        result.append({
            "id": c.id,
            "slug": c.slug,
            "language_slug": c.language_slug,
            "title": c.title,
            "description": c.description,
            "level": c.level,
            "estimated_hours": c.estimated_hours,
            "lesson_count": len(all_lessons),
            "completed_count": done,
        })
    return result


@router.get("/courses/{course_id}")
def get_course(
    course_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    course = db.query(Course).filter(Course.id == course_id).first()
    if not course:
        raise HTTPException(status_code=404, detail="Course not found.")
    completed_ids = {
        r.lesson_id
        for r in db.query(StudentCourseProgress)
        .filter(StudentCourseProgress.user_id == user.id, StudentCourseProgress.course_id == course.id)
        .all()
    }
    return {
        "id": course.id,
        "slug": course.slug,
        "language_slug": course.language_slug,
        "title": course.title,
        "description": course.description,
        "level": course.level,
        "modules": [
            {
                "id": m.id,
                "title": m.title,
                "order_index": m.order_index,
                "lessons": [
                    {
                        "id": l.id,
                        "title": l.title,
                        "order_index": l.order_index,
                        "completed": l.id in completed_ids,
                    }
                    for l in sorted(m.lessons, key=lambda x: x.order_index)
                ],
            }
            for m in sorted(course.modules, key=lambda x: x.order_index)
        ],
    }


@router.get("/lessons/{lesson_id}")
def get_lesson(
    lesson_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    lesson = db.query(Lesson).filter(Lesson.id == lesson_id).first()
    if not lesson:
        raise HTTPException(status_code=404, detail="Lesson not found.")
    done = (
        db.query(StudentCourseProgress)
        .filter(StudentCourseProgress.user_id == user.id, StudentCourseProgress.lesson_id == lesson.id)
        .first()
        is not None
    )
    return {
        "id": lesson.id,
        "course_id": lesson.module.course_id,
        "language_slug": lesson.module.course.language_slug,
        "title": lesson.title,
        "explanation": lesson.explanation,
        "objectives": lesson.objectives or [],
        "syntax": lesson.syntax,
        "code_example": lesson.code_example,
        "expected_output": lesson.expected_output,
        "common_mistakes": lesson.common_mistakes or [],
        "exercise_prompt": lesson.exercise_prompt,
        "knowledge_check": lesson.knowledge_check,
        "completed": done,
    }


@router.post("/lessons/{lesson_id}/complete")
def complete_lesson(
    lesson_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    lesson = db.query(Lesson).filter(Lesson.id == lesson_id).first()
    if not lesson:
        raise HTTPException(status_code=404, detail="Lesson not found.")
    existing = (
        db.query(StudentCourseProgress)
        .filter(StudentCourseProgress.user_id == user.id, StudentCourseProgress.lesson_id == lesson.id)
        .first()
    )
    if not existing:
        db.add(
            StudentCourseProgress(
                user_id=user.id,
                course_id=lesson.module.course_id,
                lesson_id=lesson.id,
                completed=True,
            )
        )
        log_activity(db, user.id, "codelab", "lesson_completed", duration_minutes=15, points=20)
        update_coding_streak(db, user.id)
        unlock_achievement(db, user.id, "first_lesson", "Code Explorer", "Completed your first CodeLab lesson!")
        db.commit()
    return {"lesson_id": lesson.id, "completed": True}


@router.get("/problems")
def list_problems(
    topic: Optional[str] = None,
    difficulty: Optional[str] = None,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(CodingProblem).filter(CodingProblem.is_published.is_(True))
    if topic:
        q = q.filter(CodingProblem.topic == topic.lower())
    if difficulty:
        q = q.filter(CodingProblem.difficulty == difficulty.lower())
    problems = q.all()
    attempts = {a.problem_id: a.status for a in db.query(CodingAttempt).filter(CodingAttempt.user_id == user.id).all()}
    return [
        {
            "id": p.id,
            "slug": p.slug,
            "title": p.title,
            "topic": p.topic,
            "difficulty": p.difficulty,
            "supported_languages": p.supported_languages,
            "status": attempts.get(p.id, "unsolved"),
        }
        for p in problems
    ]


@router.get("/problems/{problem_id}")
def get_problem(
    problem_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    problem = db.query(CodingProblem).filter(CodingProblem.id == problem_id).first()
    if not problem:
        raise HTTPException(status_code=404, detail="Coding problem not found.")
    # SECURITY: STRICTLY filter is_hidden=False so hidden test cases NEVER reach the browser.
    sample_cases = (
        db.query(TestCase)
        .filter(TestCase.problem_id == problem.id, TestCase.is_hidden.is_(False))
        .order_by(TestCase.order_index.asc())
        .all()
    )
    hidden_count = (
        db.query(func.count(TestCase.id))
        .filter(TestCase.problem_id == problem.id, TestCase.is_hidden.is_(True))
        .scalar()
        or 0
    )
    return {
        "id": problem.id,
        "slug": problem.slug,
        "title": problem.title,
        "topic": problem.topic,
        "difficulty": problem.difficulty,
        "description": problem.description,
        "input_format": problem.input_format,
        "output_format": problem.output_format,
        "constraints": problem.constraints,
        "hints": problem.hints or [],
        "explanation": problem.explanation,
        "supported_languages": problem.supported_languages or [],
        "starter_code": problem.starter_code or {},
        "sample_cases": [
            {"input": tc.input_data, "expected_output": tc.expected_output, "explanation": tc.explanation}
            for tc in sample_cases
        ],
        "hidden_test_count": hidden_count,
    }


@router.post("/code/run")
async def run_code(
    payload: CodeRunRequest,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    check_rate_limit(request, scope="code_run", limit_per_minute=20)
    enforce_entitlement(db, user.id, "code_runs_per_day", "Code execution")
    lang_row = db.query(ProgrammingLanguage).filter(ProgrammingLanguage.slug == payload.language.lower()).first()
    compiler_override = lang_row.compiler_id if lang_row else None
    try:
        result = await compiler_adapter.run(
            language=payload.language,
            code=payload.code,
            stdin=payload.stdin,
            compiler_override=compiler_override,
        )
    except IntegrationNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    sub = CodeSubmission(
        user_id=user.id,
        problem_id=None,
        language=payload.language.lower(),
        code=payload.code,
        stdin=payload.stdin,
        stdout=result.stdout,
        stderr=result.stderr or result.compile_output,
        verdict=result.status,
        execution_time_ms=result.execution_time_ms,
        provider=result.provider,
    )
    db.add(sub)
    db.add(UsageEvent(user_id=user.id, event_type="code_run", provider=result.provider))
    update_coding_streak(db, user.id)
    db.commit()
    return {
        "submission_id": sub.id,
        "status": result.status,
        "stdout": result.stdout,
        "stderr": result.stderr,
        "compile_output": result.compile_output,
        "exit_code": result.exit_code,
        "execution_time_ms": result.execution_time_ms,
        "provider": result.provider,
    }


@router.post("/code/submit")
async def submit_code_for_judging(
    payload: CodeSubmitRequest,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Runs student code strictly on the remote sandboxed compiler against both public
    and hidden server-side test cases. NEVER reveals hidden test inputs or expected outputs.
    """
    check_rate_limit(request, scope="code_submit", limit_per_minute=10)
    problem = db.query(CodingProblem).filter(CodingProblem.id == payload.problem_id).first()
    if not problem:
        raise HTTPException(status_code=404, detail="Problem not found.")
    if not compiler_adapter.is_configured:
        raise HTTPException(
            status_code=503,
            detail="Remote compiler is not configured. Set COMPILER_API_KEY (or JUDGE0_BASE_URL) in backend/.env to judge submissions securely.",
        )

    test_cases = (
        db.query(TestCase)
        .filter(TestCase.problem_id == problem.id)
        .order_by(TestCase.order_index.asc())
        .all()
    )
    if not test_cases:
        raise HTTPException(status_code=400, detail="Problem has no configured test cases.")

    lang_row = db.query(ProgrammingLanguage).filter(ProgrammingLanguage.slug == payload.language.lower()).first()
    compiler_override = lang_row.compiler_id if lang_row else None

    passed = 0
    final_verdict = "Accepted"
    sample_results = []
    last_stderr = ""
    total_time = 0.0

    for idx, tc in enumerate(test_cases, start=1):
        res = await compiler_adapter.run(
            language=payload.language,
            code=payload.code,
            stdin=tc.input_data,
            compiler_override=compiler_override,
        )
        if res.execution_time_ms:
            total_time += res.execution_time_ms

        actual = (res.stdout or "").strip()
        expected = tc.expected_output.strip()
        if res.status != "Accepted":
            final_verdict = res.status
            last_stderr = res.stderr or res.compile_output
            if not tc.is_hidden:
                sample_results.append({"case": idx, "passed": False, "verdict": res.status, "actual": actual})
            break

        case_passed = actual == expected
        if case_passed:
            passed += 1
        elif final_verdict == "Accepted":
            final_verdict = "Wrong Answer"

        # NEVER expose hidden test case input/expected/actual values
        if not tc.is_hidden:
            sample_results.append({
                "case": idx,
                "passed": case_passed,
                "verdict": "Accepted" if case_passed else "Wrong Answer",
                "actual": actual,
            })

    sub = CodeSubmission(
        user_id=user.id,
        problem_id=problem.id,
        language=payload.language.lower(),
        code=payload.code,
        stderr=last_stderr,
        verdict=final_verdict,
        passed_tests=passed,
        total_tests=len(test_cases),
        execution_time_ms=round(total_time, 2),
        provider=compiler_adapter.settings.compiler_provider,
    )
    db.add(sub)

    attempt = (
        db.query(CodingAttempt)
        .filter(CodingAttempt.user_id == user.id, CodingAttempt.problem_id == problem.id)
        .first()
    )
    if not attempt:
        attempt = CodingAttempt(
            user_id=user.id,
            problem_id=problem.id,
            status="solved" if final_verdict == "Accepted" else "attempted",
            attempts_count=1,
        )
        db.add(attempt)
    else:
        attempt.attempts_count += 1
        attempt.last_submitted_at = datetime.now(timezone.utc)
        if final_verdict == "Accepted":
            attempt.status = "solved"

    if final_verdict == "Accepted":
        log_activity(db, user.id, "codelab", "problem_solved", duration_minutes=20, points=50)
        unlock_achievement(db, user.id, "first_ac", "First Accepted Solution", "Solved your first coding problem!")
    update_coding_streak(db, user.id)
    db.commit()

    return {
        "submission_id": sub.id,
        "verdict": final_verdict,
        "passed_tests": passed,
        "total_tests": len(test_cases),
        "sample_results": sample_results,
        "stderr": last_stderr,
        "execution_time_ms": sub.execution_time_ms,
        "provider": sub.provider,
    }


@router.get("/submissions")
def list_submissions(
    problem_id: Optional[str] = None,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(CodeSubmission).filter(CodeSubmission.user_id == user.id)
    if problem_id:
        q = q.filter(CodeSubmission.problem_id == problem_id)
    rows = q.order_by(CodeSubmission.created_at.desc()).limit(30).all()
    return [
        {
            "id": s.id,
            "problem_id": s.problem_id,
            "language": s.language,
            "verdict": s.verdict,
            "passed_tests": s.passed_tests,
            "total_tests": s.total_tests,
            "execution_time_ms": s.execution_time_ms,
            "provider": s.provider,
            "created_at": s.created_at.isoformat() if s.created_at else None,
        }
        for s in rows
    ]


@router.get("/submissions/{submission_id}")
def get_submission(
    submission_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    s = db.query(CodeSubmission).filter(CodeSubmission.id == submission_id, CodeSubmission.user_id == user.id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Submission not found.")
    return {
        "id": s.id,
        "problem_id": s.problem_id,
        "language": s.language,
        "code": s.code,
        "stdout": s.stdout,
        "stderr": s.stderr,
        "verdict": s.verdict,
        "passed_tests": s.passed_tests,
        "total_tests": s.total_tests,
        "execution_time_ms": s.execution_time_ms,
        "provider": s.provider,
        "created_at": s.created_at.isoformat() if s.created_at else None,
    }


@router.post("/ai/debug")
async def ai_coding_mentor(
    payload: AIDebugRequest,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    check_rate_limit(request, scope="ai_debug", limit_per_minute=15)
    enforce_entitlement(db, user.id, "ai_chats_per_day", "AI Coding Mentor")
    if not ai_adapter.is_configured:
        raise HTTPException(
            status_code=503,
            detail="AI Coding Mentor is not configured yet. Set AI_PROVIDER and AI_PROVIDER_API_KEY in backend/.env.",
        )

    instructions = {
        "explain": "Explain clearly what this code does step-by-step for a college student.",
        "debug": "Identify the bug(s), explain why they happen, and show the corrected approach.",
        "hint": "Give 2-3 progressive hints ONLY. Do NOT reveal the complete solution code.",
        "optimize": "Suggest algorithmic and readability optimizations with time/space complexity comparisons.",
        "complexity": "Analyze the time and space complexity (Big-O) with clear reasoning.",
        "convert": f"Convert this code cleanly from {payload.language} to {payload.target_language or 'python'}.",
    }
    prompt = (
        f"Language: {payload.language}\n"
        f"Task: {instructions[payload.mode]}\n\n"
        f"CODE:\n```{payload.language}\n{payload.code}\n```\n"
        + (f"\nERROR OUTPUT:\n{payload.error_output}\n" if payload.error_output else "")
    )
    try:
        response = await ai_adapter.chat(
            messages=[{"role": "user", "content": prompt}],
            system_prompt="You are Ollie, StudentOS AI's encouraging coding mentor.",
            temperature=0.3,
            max_tokens=1024,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"AI mentor error: {exc}") from exc

    db.add(
        AICodeReview(
            user_id=user.id,
            language=payload.language,
            mode=payload.mode,
            code_snippet=payload.code[:4000],
            response_text=response,
        )
    )
    db.add(UsageEvent(user_id=user.id, event_type="ai_code_mentor", provider=ai_adapter.settings.ai_provider))
    db.commit()
    return {"mode": payload.mode, "response": response}


@router.get("/coding/progress")
def get_coding_progress(
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    solved = (
        db.query(func.count(CodingAttempt.id))
        .filter(CodingAttempt.user_id == user.id, CodingAttempt.status == "solved")
        .scalar()
        or 0
    )
    attempted = db.query(func.count(CodingAttempt.id)).filter(CodingAttempt.user_id == user.id).scalar() or 0
    total_subs = db.query(func.count(CodeSubmission.id)).filter(CodeSubmission.user_id == user.id).scalar() or 0
    accepted_subs = (
        db.query(func.count(CodeSubmission.id))
        .filter(CodeSubmission.user_id == user.id, CodeSubmission.verdict == "Accepted")
        .scalar()
        or 0
    )
    lessons_done = (
        db.query(func.count(StudentCourseProgress.id))
        .filter(StudentCourseProgress.user_id == user.id, StudentCourseProgress.completed.is_(True))
        .scalar()
        or 0
    )
    streak = db.query(CodingStreak).filter(CodingStreak.user_id == user.id).first()
    return {
        "problems_solved": solved,
        "problems_attempted": attempted,
        "total_submissions": total_subs,
        "accuracy_percent": round((accepted_subs / total_subs) * 100.0, 1) if total_subs else 0.0,
        "lessons_completed": lessons_done,
        "current_streak": streak.current_streak if streak else 0,
        "longest_streak": streak.longest_streak if streak else 0,
    }
