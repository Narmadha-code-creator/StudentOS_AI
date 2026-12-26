# StudentOS AI — Architecture

```
Student (Web / Mobile / Capacitor Android)
  │
  ▼
React 19 + TypeScript + Vite + Tailwind CSS + CodeMirror 6
  │  Supabase Auth Session (Access Token JWT)
  ▼
FastAPI Backend (/api/v1)
  ├── JWKS / JWT Verification (PyJWT)
  ├── Ownership & Role-Based Authorization
  ├── Transaction-local PostgreSQL RLS Context
  ├── Rate Limiting & Upload Validation
  ├── Integrations:
  │     ├── AIAdapter (openai | gemini | openrouter | ollama | none)
  │     ├── CompilerAdapter (onlinecompiler | judge0)
  │     └── StorageAdapter (Supabase private buckets)
  ▼
Shared Supabase PostgreSQL (+ pgvector)
```

All seven modules (AI Study Room, CodeLab, AI Skill Mentor, Project Evaluator, Career Launchpad, Student Portfolio, Growth Analytics) share ONE account, ONE profile, ONE database, and ONE dashboard.
