# StudentOS AI — Database Schema

All ORM models are defined under `backend/app/models/` and use UUID string primary keys and UTC timestamps.

## Modules & Tables
- **Shared:** `student_profiles`, `user_preferences`, `user_roles`, `notifications`, `consent_records`, `usage_events`, `audit_logs`, `learning_activity`, `progress_snapshots`, `student_achievements`
- **AI Study Room:** `documents`, `document_chunks`, `processing_jobs`, `conversations`, `messages`, `quizzes`, `questions`, `question_options`, `quiz_attempts`, `quiz_answers`
- **CodeLab:** `programming_languages`, `courses`, `course_modules`, `lessons`, `coding_problems`, `test_cases`, `code_submissions`, `coding_attempts`, `student_course_progress`, `coding_bookmarks`, `coding_streaks`, `ai_code_reviews`
- **Skill Mentor:** `skill_categories`, `skills`, `skill_assessments`, `assessment_questions`, `assessment_attempts`, `student_skills`, `learning_roadmaps`, `roadmap_tasks`, `roadmap_progress`, `mentor_conversations`
- **Project Evaluator:** `student_projects`, `project_files`, `project_reviews`, `project_review_items`
- **Career Launchpad:** `aptitude_categories`, `aptitude_questions`, `aptitude_attempts`, `interview_questions`, `mock_interviews`, `resumes`, `internship_listings`, `saved_internships`
- **Portfolio:** `portfolios`, `portfolio_projects`, `portfolio_certificates`, `portfolio_experiences`, `portfolio_skills`

Apply `supabase/migrations/0001_studentos_schema_rls_storage.sql` to enable `pgvector`, Row Level Security, private storage buckets, and the auth signup trigger.
