# StudentOS AI

**Learn smarter. Practise better. Build your future.**

An integrated, AI-powered student operating system built around **ONE account, ONE profile, ONE PostgreSQL database, ONE dashboard, and SEVEN connected modules** — featuring **Ollie the Wise Owl** (extracted directly from the founder-supplied artwork) as the official study companion.

---

## Architecture

- **Frontend:** React 19, TypeScript, Vite, Tailwind CSS v4, React Router, TanStack Query, CodeMirror 6, Lucide React, Capacitor (Android-ready)
- **Backend:** Python, FastAPI, Pydantic, SQLAlchemy 2, Alembic, PyMuPDF (`fitz`), PyJWT (JWKS/asymmetric verification), `httpx`
- **Database & Auth:** Supabase PostgreSQL + `pgvector` + Row Level Security (RLS) + Supabase Auth + private Supabase Storage buckets
- **AI Adapter:** Provider-independent (`openai`, `gemini`, `openrouter`, `ollama`, or honest `none` state)
- **Compiler Adapter:** Remote sandboxed execution via `OnlineCompiler.io` (`POST /api/run-code-sync/`) with `Judge0 CE` adapter path — never executes student code inside FastAPI

---

## Official Mascot — Ollie

Extracted cleanly from the founder-supplied poster without redrawing or replacing Ollie:
- `frontend/public/mascot/ollie-original-poster.webp` (original full poster — Welcome/Auth/Help panels only)
- `frontend/public/mascot/ollie-reference.webp` (canonical reference copy)
- `frontend/public/mascot/ollie-character.webp` & `.png` (full-body transparent cutout)
- `frontend/public/mascot/ollie-avatar.webp` & `.png` (256×256 crisp head/cap/glasses avatar for sidebar & floating chat)
- `frontend/public/mascot/ollie-upper.webp` (upper-body crop)

---

## Quick Start (Local Development)

### 1. Backend
```bash
cd backend
cp .env.example .env
# Fill in SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY, SUPABASE_SECRET_KEY, DATABASE_URL, etc.
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
API docs: http://localhost:8000/docs  
Health check: http://localhost:8000/api/v1/health

### 2. Frontend
```bash
cd frontend
cp .env.example .env
# Fill in VITE_SUPABASE_URL and VITE_SUPABASE_PUBLISHABLE_KEY
npm install
npm run dev
```
App URL: http://localhost:5173

### 3. Supabase Database & RLS Setup
Run `supabase/migrations/0001_studentos_schema_rls_storage.sql` inside **Supabase Dashboard → SQL Editor** after creating tables (via SQLAlchemy or Alembic migrations). This enables:
- `pgvector` extension
- Row Level Security (`auth.uid()::text = user_id`) on all user-owned tables
- Hidden coding test-case isolation (`is_hidden = false` only)
- Public-only published portfolio read policy
- Private storage buckets (`student-documents`, `project-files`, `profile-images`, `certificates`) with owner-prefix policies
- Safe auth-user signup trigger (`handle_new_auth_user`)

### 4. Run Automated Tests
```bash
cd backend
python -m pytest app/tests/test_api_integration.py -v
```
