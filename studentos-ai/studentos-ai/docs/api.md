# StudentOS AI — REST API (`/api/v1`)

Interactive OpenAPI/Swagger documentation is available at `http://localhost:8000/docs` when FastAPI is running.

- **Shared:** `GET /health`, `GET /auth/profile`, `GET /profile`, `PUT /profile`, `PUT /preferences`, `GET /dashboard`, `GET /notifications`, `PATCH /notifications/{id}/read`, `GET /account`, `GET /account/export`, `DELETE /account`, `POST /ollie/chat`
- **Study Room:** `POST /documents/upload`, `GET /documents`, `GET /documents/{id}`, `GET /documents/{id}/status`, `POST /documents/{id}/reprocess`, `DELETE /documents/{id}`, `POST /chat`, `GET /conversations`, `POST /quizzes/generate`, `GET /quizzes/{id}`, `POST /quizzes/{id}/submit`, `GET /quiz-attempts`
- **CodeLab:** `GET /languages`, `GET /courses`, `GET /courses/{id}`, `GET /lessons/{id}`, `POST /lessons/{id}/complete`, `GET /problems`, `GET /problems/{id}`, `POST /code/run`, `POST /code/submit`, `GET /submissions`, `GET /submissions/{id}`, `POST /ai/debug`, `GET /coding/progress`
- **Skill Mentor:** `GET /skills/assessments`, `POST /skills/assessments`, `GET /skills/profile`, `GET /roadmaps`, `POST /roadmaps/generate`, `PATCH /roadmaps/tasks/{id}`, `POST /mentor/chat`
- **Projects:** `POST /projects`, `GET /projects`, `GET /projects/{id}`, `POST /projects/{id}/files`, `POST /projects/{id}/review`, `GET /projects/{id}/report`
- **Career:** `GET /aptitude/questions`, `POST /aptitude/submit`, `GET /aptitude/history`, `GET /interviews/questions`, `POST /interviews/mock`, `POST /interviews/{id}/respond`, `GET /internships`, `POST /internships/{id}/save`, `POST /resumes`, `GET /resumes`
- **Portfolio:** `GET /portfolio`, `PUT /portfolio`, `POST /portfolio/projects`, `POST /portfolio/certificates`, `GET /public/portfolio/{slug}`
- **Analytics:** `GET /analytics/overview`, `GET /analytics/learning`, `GET /analytics/coding`, `GET /analytics/skills`, `GET /analytics/career`
- **Admin (server-side role check):** `GET /admin/overview`, `GET /admin/users`, `PATCH /admin/users/{user_id}/role`, `POST /admin/internships`
