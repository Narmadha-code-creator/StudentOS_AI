from __future__ import annotations

import os
import tempfile
import uuid
from datetime import datetime, timedelta, timezone

import pymupdf
import jwt
import pytest
from fastapi.testclient import TestClient

# Configure isolated test environment BEFORE importing app
_TMP_DIR = tempfile.mkdtemp(prefix="studentos_test_")
TEST_DB = os.path.join(_TMP_DIR, "test.db")
TEST_JWT_SECRET = "unit-test-only-hs256-secret-not-for-prod-123456"

os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB}"
os.environ["SUPABASE_URL"] = "https://example-test.supabase.co"
os.environ["SUPABASE_JWT_SECRET"] = TEST_JWT_SECRET
os.environ["STORAGE_BACKEND"] = "local_dev_only"
os.environ["LOCAL_STORAGE_DIR"] = os.path.join(_TMP_DIR, "storage")
os.environ["AI_PROVIDER"] = "none"
os.environ["COMPILER_API_KEY"] = ""
os.environ["ADMIN_EMAILS"] = "admin@studentos.test"

from app.core.config import get_settings
from app.core.database import Base, get_engine, reset_engine
from app.main import create_app

get_settings.cache_clear()
reset_engine()


def _make_token(user_id: str, email: str, full_name: str = "Test Student", expired: bool = False) -> str:
    now = datetime.now(timezone.utc)
    exp = now - timedelta(minutes=5) if expired else now + timedelta(hours=1)
    payload = {
        "sub": user_id,
        "email": email,
        "iss": "https://example-test.supabase.co/auth/v1",
        "exp": int(exp.timestamp()),
        "user_metadata": {"full_name": full_name},
    }
    return jwt.encode(payload, TEST_JWT_SECRET, algorithm="HS256")


def _build_pdf_bytes(text: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    data = doc.tobytes()
    doc.close()
    return data


@pytest.fixture(scope="module")
def client():
    os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB}"
    os.environ["SUPABASE_URL"] = "https://example-test.supabase.co"
    os.environ["SUPABASE_JWT_SECRET"] = TEST_JWT_SECRET
    os.environ["STORAGE_BACKEND"] = "local_dev_only"
    os.environ["LOCAL_STORAGE_DIR"] = os.path.join(_TMP_DIR, "storage")
    os.environ["AI_PROVIDER"] = "none"
    os.environ["COMPILER_API_KEY"] = ""
    os.environ["ADMIN_EMAILS"] = "admin@studentos.test"
    get_settings.cache_clear()
    reset_engine()
    app = create_app()
    with TestClient(app) as c:
        yield c


def test_health_endpoint(client: TestClient):
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["database"]["connected"] is True
    assert body["integrations"]["ai"]["configured"] is False
    assert body["integrations"]["compiler"]["configured"] is False


def test_jwt_missing_and_invalid_and_expired_rejected(client: TestClient):
    assert client.get("/api/v1/profile").status_code == 401
    assert client.get("/api/v1/profile", headers={"Authorization": "Bearer not.a.jwt"}).status_code == 401
    expired_tok = _make_token(str(uuid.uuid4()), "exp@test.com", expired=True)
    assert client.get("/api/v1/profile", headers={"Authorization": f"Bearer {expired_tok}"}).status_code == 401


def test_full_integrated_student_journey_and_isolation(client: TestClient):
    alice_id = str(uuid.uuid4())
    bob_id = str(uuid.uuid4())
    admin_id = str(uuid.uuid4())
    alice_h = {"Authorization": f"Bearer {_make_token(alice_id, 'alice@studentos.test', 'Alice Kumar')}"}
    bob_h = {"Authorization": f"Bearer {_make_token(bob_id, 'bob@studentos.test', 'Bob Raj')}"}
    admin_h = {"Authorization": f"Bearer {_make_token(admin_id, 'admin@studentos.test', 'Founder Admin')}"}

    # 1. Profile auto-provisioning (idempotent)
    r1 = client.get("/api/v1/auth/profile", headers=alice_h)
    r2 = client.get("/api/v1/auth/profile", headers=alice_h)
    assert r1.status_code == 200 and r2.status_code == 200
    assert r1.json()["profile"]["id"] == r2.json()["profile"]["id"]

    # 2. Profile update
    up = client.put("/api/v1/profile", headers=alice_h, json={"college": "Anna University", "degree": "B.E. CSE", "graduation_year": 2027})
    assert up.status_code == 200 and up.json()["college"] == "Anna University"

    # 3. PDF upload, PyMuPDF extraction & cross-user ownership protection
    pdf = _build_pdf_bytes("Binary search runs in logarithmic time O(log n) on a sorted array. Merge sort uses divide and conquer.")
    u = client.post("/api/v1/documents/upload", headers=alice_h, files={"file": ("dsa_notes.pdf", pdf, "application/pdf")})
    assert u.status_code == 201, u.text
    doc_id = u.json()["id"]

    # BackgroundTask runs synchronously inside TestClient
    st = client.get(f"/api/v1/documents/{doc_id}/status", headers=alice_h)
    assert st.status_code == 200 and st.json()["status"] == "completed"
    assert st.json()["page_count"] == 1

    # Bob MUST NOT access Alice's PDF (IDOR check)
    assert client.get(f"/api/v1/documents/{doc_id}", headers=bob_h).status_code == 404
    assert client.delete(f"/api/v1/documents/{doc_id}", headers=bob_h).status_code == 404

    # 4. RAG query returns genuine page citation & honest ai_configured=False
    chat = client.post("/api/v1/chat", headers=alice_h, json={"document_id": doc_id, "question": "What is the complexity of binary search?"})
    assert chat.status_code == 200
    assert chat.json()["ai_configured"] is False
    assert chat.json()["citations"][0]["page"] == 1

    # 5. CodeLab curriculum & hidden test-case isolation
    langs = client.get("/api/v1/languages")
    assert langs.status_code == 200 and len(langs.json()["languages"]) == 8

    courses = client.get("/api/v1/courses", headers=alice_h)
    assert courses.status_code == 200 and len(courses.json()) >= 1
    course_detail = client.get(f"/api/v1/courses/{courses.json()[0]['id']}", headers=alice_h).json()
    first_lesson_id = course_detail["modules"][0]["lessons"][0]["id"]
    assert client.post(f"/api/v1/lessons/{first_lesson_id}/complete", headers=alice_h).status_code == 200

    probs = client.get("/api/v1/problems", headers=alice_h).json()
    p_detail = client.get(f"/api/v1/problems/{probs[0]['id']}", headers=alice_h).json()
    assert len(p_detail["sample_cases"]) == 2
    assert p_detail["hidden_test_count"] == 2
    # Confirm no hidden test case fields leaked
    assert "is_hidden" not in str(p_detail)

    # Compiler honestly reports 503 when COMPILER_API_KEY is missing
    assert client.post("/api/v1/code/run", headers=alice_h, json={"language": "python", "code": "print(1)"}).status_code == 503

    # 6. Skill assessment & personalized roadmap
    assess = client.get("/api/v1/skills/assessments").json()[0]
    answers = {q["id"]: 0 for q in assess["questions"]}
    sa = client.post("/api/v1/skills/assessments", headers=alice_h, json={"assessment_id": assess["id"], "answers": answers})
    assert sa.status_code == 200 and "breakdown" in sa.json()

    rm = client.post("/api/v1/roadmaps/generate", headers=alice_h, json={"target_role": "Backend Engineer", "weekly_hours": 10})
    assert rm.status_code == 201
    rms = client.get("/api/v1/roadmaps", headers=alice_h).json()
    task_id = rms[0]["tasks"][0]["id"]
    assert client.patch(f"/api/v1/roadmaps/tasks/{task_id}", headers=alice_h, json={"is_completed": True}).status_code == 200

    # 7. Project Evaluator
    pr = client.post("/api/v1/projects", headers=alice_h, json={"title": "Smart Campus App", "description": "Attendance and timetable automation for colleges.", "tech_stack": ["React", "FastAPI"]})
    assert pr.status_code == 201
    assert client.get(f"/api/v1/projects/{pr.json()['id']}", headers=bob_h).status_code == 404

    # 8. Career: Aptitude, Resume, Internships (empty honest state)
    apt = client.get("/api/v1/aptitude/questions").json()
    apt_res = client.post("/api/v1/aptitude/submit", headers=alice_h, json={"category_slug": "all", "answers": {apt["questions"][0]["id"]: 2}})
    assert apt_res.status_code == 200 and apt_res.json()["score"] == 1
    res = client.post("/api/v1/resumes", headers=alice_h, json={"title": "Campus Placement Resume", "skills_json": ["Python", "SQL"]})
    assert res.status_code == 201
    assert client.get("/api/v1/internships", headers=alice_h).json()["listings"] == []

    # 9. Portfolio private -> public visibility
    port = client.get("/api/v1/portfolio", headers=alice_h).json()
    slug = port["slug"]
    assert client.get(f"/api/v1/public/portfolio/{slug}").status_code == 404
    client.put("/api/v1/portfolio", headers=alice_h, json={"is_public": True, "headline": "Aspiring Backend Dev"})
    pub = client.get(f"/api/v1/public/portfolio/{slug}")
    assert pub.status_code == 200 and pub.json()["headline"] == "Aspiring Backend Dev"

    # 10. Unified Analytics & Dashboard reflect real database records
    dash = client.get("/api/v1/dashboard", headers=alice_h).json()
    assert dash["stats"]["documents_uploaded"] == 1
    assert dash["stats"]["lessons_completed"] == 1
    assert dash["stats"]["projects_submitted"] == 1
    assert dash["stats"]["aptitude_attempts"] == 1

    # 11. Admin RBAC protection
    assert client.get("/api/v1/admin/overview", headers=alice_h).status_code == 403
    adm = client.get("/api/v1/admin/overview", headers=admin_h)
    assert adm.status_code == 200 and adm.json()["users_count"] == 1
    # Verify Bob can provision his own isolated profile without seeing Alice's data
    assert client.get("/api/v1/auth/profile", headers=bob_h).status_code == 200
    assert client.get("/api/v1/admin/overview", headers=admin_h).json()["users_count"] == 2
