# Deployment & Free-Tier Guide (Initial Budget: ₹0)

## Recommended Free-Tier Stack
- **Database, Auth & Storage:** Supabase Free Tier (PostgreSQL + `pgvector`, 500 MB DB, 1 GB Storage, 50,000 MAUs)
- **Frontend Hosting:** Vercel / Netlify / Cloudflare Pages (connect GitHub, root `frontend`, build `npm run build`, output `dist`)
- **Backend Hosting:** Render / Railway / Fly.io free/starter tier or Docker Compose on a free VPS
- **Code Execution:** OnlineCompiler.io free API key (https://api.onlinecompiler.io/compilers/api-keys/ — check current quota/terms)
- **AI LLM:** Gemini AI Studio free tier, OpenRouter free models, or local Ollama during development

## Required Production Environment Variables
### Frontend
- `VITE_SUPABASE_URL`
- `VITE_SUPABASE_PUBLISHABLE_KEY`
- `VITE_API_BASE_URL` (your deployed FastAPI URL + `/api/v1`)

### Backend
- `ENVIRONMENT=production`
- `CORS_ORIGINS=https://your-frontend-domain.com`
- `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, `SUPABASE_SECRET_KEY`
- `DATABASE_URL` (Supabase Session Pooler URI)
- `AI_PROVIDER`, `AI_PROVIDER_API_KEY`, `AI_MODEL`
- `COMPILER_PROVIDER=onlinecompiler`, `COMPILER_API_KEY`
- `ADMIN_EMAILS=founder@yourdomain.com`

## Android (Capacitor)
```bash
cd frontend
npm run build
npx cap add android
npx cap sync android
npx cap open android
```
