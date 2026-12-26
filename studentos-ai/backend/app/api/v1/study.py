from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Request, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db, get_session_factory
from app.core.security import (
    AuthenticatedUser,
    check_rate_limit,
    get_current_user,
    sanitize_filename,
    validate_file_magic,
    validate_upload_extension,
)
from app.integrations.ai.adapter import IntegrationNotConfiguredError, ai_adapter
from app.integrations.storage.adapter import storage_adapter
from app.models.shared import UsageEvent
from app.models.study import (
    Conversation,
    Document,
    DocumentChunk,
    Message,
    ProcessingJob,
    Question,
    QuestionOption,
    Quiz,
    QuizAnswer,
    QuizAttempt,
)
from app.services.activity import log_activity, unlock_achievement
from app.services.entitlements import enforce_entitlement
from app.services.pdf_pipeline import (
    build_rag_prompt,
    chunk_pages,
    extract_pdf_pages,
    retrieve_relevant_chunks,
    try_embed_texts,
)

router = APIRouter(tags=["AI Study Room"])


class StudyChatRequest(BaseModel):
    document_id: str
    question: str = Field(..., min_length=2, max_length=2000)
    conversation_id: Optional[str] = None
    language: str = Field(default="en", pattern="^(en|ta)$")


class QuizGenerateRequest(BaseModel):
    document_id: str
    question_count: int = Field(default=5)
    difficulty: str = Field(default="medium", pattern="^(easy|medium|hard)$")
    language: str = Field(default="en", pattern="^(en|ta)$")


class QuizSubmitAnswer(BaseModel):
    question_id: str
    selected_option_id: Optional[str] = None


class QuizSubmitRequest(BaseModel):
    answers: list[QuizSubmitAnswer]


def _serialize_document(d: Document, signed_url: str | None = None) -> dict:
    return {
        "id": d.id,
        "title": d.title,
        "original_filename": d.original_filename,
        "file_size_bytes": d.file_size_bytes,
        "page_count": d.page_count,
        "status": d.status,
        "error_message": d.error_message,
        "is_scanned_warning": d.is_scanned_warning,
        "summary_text": d.summary_text,
        "signed_url": signed_url,
        "created_at": d.created_at.isoformat() if d.created_at else None,
        "updated_at": d.updated_at.isoformat() if d.updated_at else None,
    }


async def _process_document_task(document_id: str, job_id: str, pdf_bytes: bytes) -> None:
    factory = get_session_factory()
    if factory is None:
        return
    db = factory()
    try:
        doc = db.query(Document).filter(Document.id == document_id).first()
        job = db.query(ProcessingJob).filter(ProcessingJob.id == job_id).first()
        if not doc:
            return
        doc.status = "processing"
        if job:
            job.status = "processing"
            job.started_at = datetime.now(timezone.utc)
        db.commit()

        page_count, pages, is_scanned = extract_pdf_pages(pdf_bytes)
        doc.page_count = page_count
        doc.is_scanned_warning = is_scanned

        # Clear old chunks if reprocessing
        db.query(DocumentChunk).filter(DocumentChunk.document_id == doc.id).delete()

        chunks = chunk_pages(pages)
        embeddings = await try_embed_texts([c[2] for c in chunks[:100]]) if chunks else None

        for idx, (page_num, chunk_idx, content) in enumerate(chunks):
            emb = embeddings[idx] if embeddings and idx < len(embeddings) else None
            db.add(
                DocumentChunk(
                    document_id=doc.id,
                    user_id=doc.user_id,
                    page_number=page_num,
                    chunk_index=chunk_idx,
                    content=content,
                    embedding=emb,
                    token_estimate=max(1, len(content) // 4),
                )
            )

        doc.status = "completed"
        doc.error_message = (
            "This PDF appears to be scanned (very little extractable text). OCR support is planned for a future update."
            if is_scanned
            else None
        )
        if job:
            job.status = "completed"
            job.completed_at = datetime.now(timezone.utc)
        db.commit()
    except Exception as exc:
        doc = db.query(Document).filter(Document.id == document_id).first()
        job = db.query(ProcessingJob).filter(ProcessingJob.id == job_id).first()
        if doc:
            doc.status = "failed"
            doc.error_message = str(exc)[:500]
        if job:
            job.status = "failed"
            job.error_message = str(exc)[:500]
            job.completed_at = datetime.now(timezone.utc)
        db.commit()
    finally:
        db.close()


@router.post("/documents/upload", status_code=status.HTTP_201_CREATED)
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    enforce_entitlement(db, user.id, "pdfs_per_month", "PDF upload")
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing filename.")
    safe_name = sanitize_filename(file.filename)
    ext = validate_upload_extension(safe_name, allowed={"pdf"})
    content = await file.read()
    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    if len(content) == 0:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(content) > max_bytes:
        raise HTTPException(status_code=413, detail=f"File exceeds {settings.max_upload_size_mb} MB limit.")
    validate_file_magic(ext, content)

    object_path = storage_adapter.build_object_path(user.id, ext)
    try:
        await storage_adapter.upload("student-documents", object_path, content, "application/pdf")
    except IntegrationNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    doc = Document(
        user_id=user.id,
        title=safe_name.rsplit(".", 1)[0].replace("_", " ").strip() or "Study PDF",
        original_filename=safe_name,
        storage_bucket="student-documents",
        storage_path=object_path,
        mime_type="application/pdf",
        file_size_bytes=len(content),
        status="uploaded",
    )
    db.add(doc)
    db.flush()

    job = ProcessingJob(user_id=user.id, document_id=doc.id, job_type="pdf_ingest", status="queued")
    db.add(job)
    log_activity(db, user.id, "study-room", "document_upload", duration_minutes=2, points=15)
    unlock_achievement(db, user.id, "first_pdf", "First Study PDF", "Uploaded your first document to AI Study Room!")
    db.commit()
    db.refresh(doc)
    db.refresh(job)

    background_tasks.add_task(_process_document_task, doc.id, job.id, content)
    return _serialize_document(doc)


@router.get("/documents")
def list_documents(
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    docs = db.query(Document).filter(Document.user_id == user.id).order_by(Document.created_at.desc()).all()
    return [_serialize_document(d) for d in docs]


@router.get("/documents/{document_id}")
async def get_document(
    document_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.id == document_id, Document.user_id == user.id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    signed_url = await storage_adapter.create_signed_url(doc.storage_bucket, doc.storage_path)
    chunk_count = db.query(DocumentChunk).filter(DocumentChunk.document_id == doc.id).count()
    data = _serialize_document(doc, signed_url=signed_url)
    data["chunk_count"] = chunk_count
    return data


@router.get("/documents/{document_id}/status")
def get_document_status(
    document_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.id == document_id, Document.user_id == user.id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    return {
        "id": doc.id,
        "status": doc.status,
        "page_count": doc.page_count,
        "is_scanned_warning": doc.is_scanned_warning,
        "error_message": doc.error_message,
    }


@router.post("/documents/{document_id}/reprocess")
async def reprocess_document(
    document_id: str,
    background_tasks: BackgroundTasks,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.id == document_id, Document.user_id == user.id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    try:
        pdf_bytes = await storage_adapter.download(doc.storage_bucket, doc.storage_path)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Unable to fetch stored document: {exc}") from exc

    doc.status = "uploaded"
    job = ProcessingJob(user_id=user.id, document_id=doc.id, job_type="pdf_reprocess", status="queued")
    db.add(job)
    db.commit()
    db.refresh(job)
    background_tasks.add_task(_process_document_task, doc.id, job.id, pdf_bytes)
    return {"id": doc.id, "status": "uploaded", "job_id": job.id}


@router.delete("/documents/{document_id}")
async def delete_document(
    document_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.id == document_id, Document.user_id == user.id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    await storage_adapter.delete(doc.storage_bucket, doc.storage_path)
    db.delete(doc)
    db.commit()
    return {"deleted": True, "id": document_id}


@router.post("/chat")
async def study_rag_chat(
    payload: StudyChatRequest,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    check_rate_limit(request, scope="study_chat", limit_per_minute=20)
    enforce_entitlement(db, user.id, "ai_chats_per_day", "AI Study Room chat")
    doc = db.query(Document).filter(Document.id == payload.document_id, Document.user_id == user.id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    if doc.status != "completed":
        raise HTTPException(status_code=409, detail=f"Document is still '{doc.status}'. Wait for processing to finish.")

    # Resolve or create conversation
    conv = None
    if payload.conversation_id:
        conv = (
            db.query(Conversation)
            .filter(Conversation.id == payload.conversation_id, Conversation.user_id == user.id)
            .first()
        )
    if not conv:
        conv = Conversation(
            user_id=user.id,
            document_id=doc.id,
            module="study-room",
            title=payload.question[:80],
            language=payload.language,
        )
        db.add(conv)
        db.flush()

    db.add(Message(conversation_id=conv.id, user_id=user.id, role="user", content=payload.question))

    query_embs = await try_embed_texts([payload.question])
    q_emb = query_embs[0] if query_embs else None
    retrieved = retrieve_relevant_chunks(db, user.id, doc.id, payload.question, query_embedding=q_emb, top_k=5)

    if not retrieved:
        answer = "The uploaded document does not contain sufficient information to answer this question."
        citations: list[dict] = []
        db.add(Message(conversation_id=conv.id, user_id=user.id, role="assistant", content=answer, citations=citations))
        db.commit()
        return {"conversation_id": conv.id, "answer": answer, "citations": citations, "ai_configured": ai_adapter.is_configured}

    prompt, citations = build_rag_prompt(payload.question, retrieved, language=payload.language)

    if not ai_adapter.is_configured:
        # Honest response: return matched document excerpts with exact page numbers, NO fabricated AI synthesis!
        excerpt_msg = (
            "AI synthesis is not configured yet (set AI_PROVIDER and AI_PROVIDER_API_KEY in backend/.env). "
            "However, here are the exact matching page citations found inside your PDF:"
        )
        db.commit()
        return {
            "conversation_id": conv.id,
            "answer": excerpt_msg,
            "citations": citations,
            "ai_configured": False,
        }

    try:
        answer = await ai_adapter.chat(messages=[{"role": "user", "content": prompt}], temperature=0.2, max_tokens=900)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"AI provider error: {exc}") from exc

    db.add(Message(conversation_id=conv.id, user_id=user.id, role="assistant", content=answer, citations=citations))
    db.add(UsageEvent(user_id=user.id, event_type="study_rag_chat", provider=ai_adapter.settings.ai_provider))
    log_activity(db, user.id, "study-room", "rag_question", duration_minutes=3, points=10)
    db.commit()
    return {"conversation_id": conv.id, "answer": answer, "citations": citations, "ai_configured": True}


@router.get("/conversations")
def list_conversations(
    document_id: Optional[str] = None,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Conversation).filter(Conversation.user_id == user.id)
    if document_id:
        q = q.filter(Conversation.document_id == document_id)
    convs = q.order_by(Conversation.updated_at.desc()).limit(30).all()
    return [
        {
            "id": c.id,
            "document_id": c.document_id,
            "title": c.title,
            "language": c.language,
            "messages": [
                {
                    "id": m.id,
                    "role": m.role,
                    "content": m.content,
                    "citations": m.citations or [],
                    "created_at": m.created_at.isoformat() if m.created_at else None,
                }
                for m in sorted(c.messages, key=lambda x: x.created_at)
            ],
        }
        for c in convs
    ]


@router.post("/quizzes/generate")
async def generate_quiz(
    payload: QuizGenerateRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.question_count not in (5, 10, 15, 20):
        raise HTTPException(status_code=400, detail="question_count must be one of 5, 10, 15, or 20.")
    enforce_entitlement(db, user.id, "quizzes_per_month", "AI Quiz generation")
    doc = db.query(Document).filter(Document.id == payload.document_id, Document.user_id == user.id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    if doc.status != "completed":
        raise HTTPException(status_code=409, detail="Document must finish processing before generating a quiz.")
    if not ai_adapter.is_configured:
        raise HTTPException(
            status_code=503,
            detail="AI provider is not configured. Add AI_PROVIDER and AI_PROVIDER_API_KEY in backend/.env to generate quizzes from PDFs.",
        )

    chunks = (
        db.query(DocumentChunk)
        .filter(DocumentChunk.document_id == doc.id, DocumentChunk.user_id == user.id)
        .order_by(DocumentChunk.chunk_index.asc())
        .limit(12)
        .all()
    )
    if not chunks:
        raise HTTPException(status_code=400, detail="No extractable text found in this document.")

    context = "\n\n".join(f"[PAGE {c.page_number}]\n{c.content}" for c in chunks)
    prompt = (
        f"Generate {payload.question_count} multiple-choice questions ({payload.difficulty} difficulty) "
        f"strictly from the document excerpts below. Language: {'Tamil' if payload.language == 'ta' else 'English'}.\n"
        f'Return JSON: {{"questions": [{{"prompt": "...", "options": ["...", "...", "...", "..."], '
        f'"correct_index": 0, "explanation": "...", "source_page": 1}}]}}.\n\n'
        f"EXCERPTS:\n{context[:12000]}"
    )
    try:
        data = await ai_adapter.chat_json(prompt, system_prompt="You are an expert academic quiz creator.")
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Quiz generation failed: {exc}") from exc

    raw_qs = data.get("questions") or []
    if not raw_qs:
        raise HTTPException(status_code=502, detail="AI provider returned no valid questions.")

    quiz = Quiz(
        user_id=user.id,
        document_id=doc.id,
        title=f"{doc.title} — {payload.difficulty.title()} Quiz",
        difficulty=payload.difficulty,
        question_count=len(raw_qs),
        language=payload.language,
    )
    db.add(quiz)
    db.flush()

    labels = ["A", "B", "C", "D"]
    for idx, q in enumerate(raw_qs):
        opts = q.get("options") or []
        if len(opts) != 4:
            continue
        correct_idx = int(q.get("correct_index", 0))
        if correct_idx not in (0, 1, 2, 3):
            correct_idx = 0
        q_row = Question(
            quiz_id=quiz.id,
            prompt=str(q.get("prompt", "")),
            explanation=str(q.get("explanation", "")),
            source_page=q.get("source_page"),
            order_index=idx + 1,
        )
        db.add(q_row)
        db.flush()
        for oi, opt_text in enumerate(opts):
            db.add(
                QuestionOption(
                    question_id=q_row.id,
                    label=labels[oi],
                    text=str(opt_text),
                    is_correct=(oi == correct_idx),
                )
            )
    db.commit()
    db.refresh(quiz)
    return _serialize_quiz(quiz, include_answers=False)


def _serialize_quiz(quiz: Quiz, include_answers: bool = False) -> dict:
    return {
        "id": quiz.id,
        "document_id": quiz.document_id,
        "title": quiz.title,
        "difficulty": quiz.difficulty,
        "question_count": len(quiz.questions),
        "language": quiz.language,
        "created_at": quiz.created_at.isoformat() if quiz.created_at else None,
        "questions": [
            {
                "id": q.id,
                "prompt": q.prompt,
                "source_page": q.source_page,
                "explanation": q.explanation if include_answers else None,
                "options": [
                    {
                        "id": o.id,
                        "label": o.label,
                        "text": o.text,
                        **({"is_correct": o.is_correct} if include_answers else {}),
                    }
                    for o in sorted(q.options, key=lambda x: x.label)
                ],
            }
            for q in sorted(quiz.questions, key=lambda x: x.order_index)
        ],
    }


@router.get("/quizzes/{quiz_id}")
def get_quiz(
    quiz_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    quiz = db.query(Quiz).filter(Quiz.id == quiz_id, Quiz.user_id == user.id).first()
    if not quiz:
        raise HTTPException(status_code=404, detail="Quiz not found.")
    return _serialize_quiz(quiz, include_answers=False)


@router.post("/quizzes/{quiz_id}/submit")
def submit_quiz(
    quiz_id: str,
    payload: QuizSubmitRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    quiz = db.query(Quiz).filter(Quiz.id == quiz_id, Quiz.user_id == user.id).first()
    if not quiz:
        raise HTTPException(status_code=404, detail="Quiz not found.")

    answer_map = {a.question_id: a.selected_option_id for a in payload.answers}
    score = 0
    total = len(quiz.questions)
    attempt = QuizAttempt(quiz_id=quiz.id, user_id=user.id, score=0, total_questions=total, percentage=0.0)
    db.add(attempt)
    db.flush()

    review = []
    for q in sorted(quiz.questions, key=lambda x: x.order_index):
        selected_id = answer_map.get(q.id)
        correct_opt = next((o for o in q.options if o.is_correct), None)
        is_correct = bool(selected_id and correct_opt and selected_id == correct_opt.id)
        if is_correct:
            score += 1
        db.add(QuizAnswer(attempt_id=attempt.id, question_id=q.id, selected_option_id=selected_id, is_correct=is_correct))
        review.append({
            "question_id": q.id,
            "prompt": q.prompt,
            "selected_option_id": selected_id,
            "correct_option_id": correct_opt.id if correct_opt else None,
            "is_correct": is_correct,
            "explanation": q.explanation,
            "source_page": q.source_page,
        })

    pct = round((score / total) * 100.0, 2) if total else 0.0
    attempt.score = score
    attempt.percentage = pct
    log_activity(db, user.id, "study-room", "quiz_submitted", duration_minutes=10, points=25)
    db.commit()
    return {
        "attempt_id": attempt.id,
        "quiz_id": quiz.id,
        "score": score,
        "total_questions": total,
        "percentage": pct,
        "review": review,
    }


@router.get("/quiz-attempts")
def list_quiz_attempts(
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    attempts = (
        db.query(QuizAttempt)
        .filter(QuizAttempt.user_id == user.id)
        .order_by(QuizAttempt.submitted_at.desc())
        .limit(40)
        .all()
    )
    return [
        {
            "id": a.id,
            "quiz_id": a.quiz_id,
            "score": a.score,
            "total_questions": a.total_questions,
            "percentage": a.percentage,
            "submitted_at": a.submitted_at.isoformat() if a.submitted_at else None,
        }
        for a in attempts
    ]
