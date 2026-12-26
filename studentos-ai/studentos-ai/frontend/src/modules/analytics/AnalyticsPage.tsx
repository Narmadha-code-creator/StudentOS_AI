import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { BarChart3, Flame, Trophy } from 'lucide-react';
import { apiFetch } from '../../services/api';
import { OllieCompanion } from '../../components/ollie/OllieMascot';

export function AnalyticsPage() {
  const { data: overview } = useQuery({
    queryKey: ['analytics-overview'],
    queryFn: () =>
      apiFetch<{
        total_points: number;
        total_minutes: number;
        total_actions: number;
        current_streak: number;
        longest_streak: number;
        by_module: Record<string, number>;
        achievements: Array<{ code: string; title: string; description: string }>;
      }>('/analytics/overview'),
  });

  const { data: learning } = useQuery({
    queryKey: ['analytics-learning'],
    queryFn: () => apiFetch<{ documents_uploaded: number; quizzes_taken: number; average_quiz_score: number; lessons_completed: number }>('/analytics/learning'),
  });

  const { data: coding } = useQuery({
    queryKey: ['analytics-coding'],
    queryFn: () => apiFetch<{ problems_solved: number; total_submissions: number; accuracy_percent: number }>('/analytics/coding'),
  });

  const { data: career } = useQuery({
    queryKey: ['analytics-career'],
    queryFn: () => apiFetch<{ aptitude_attempts: number; average_aptitude_score: number; resumes_created: number; projects_submitted: number }>('/analytics/career'),
  });

  return (
    <div className="space-y-6">
      <OllieCompanion
        compact
        message="Every chart and number below comes straight from your real PostgreSQL records — zero fabricated progress!"
      />

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="ollie-card p-5">
          <Trophy className="h-5 w-5 text-[#FFC247] mb-2" />
          <p className="text-2xl font-extrabold text-[#17164B] dark:text-white">{overview?.total_points ?? 0}</p>
          <p className="text-xs text-[#74748F]">Total XP Earned</p>
        </div>
        <div className="ollie-card p-5">
          <Flame className="h-5 w-5 text-[#E85D75] mb-2" />
          <p className="text-2xl font-extrabold text-[#17164B] dark:text-white">{overview?.current_streak ?? 0} days</p>
          <p className="text-xs text-[#74748F]">Current Streak (Best: {overview?.longest_streak ?? 0})</p>
        </div>
        <div className="ollie-card p-5">
          <BarChart3 className="h-5 w-5 text-[#6546D8] mb-2" />
          <p className="text-2xl font-extrabold text-[#17164B] dark:text-white">{learning?.average_quiz_score ?? 0}%</p>
          <p className="text-xs text-[#74748F]">Average Quiz Score</p>
        </div>
        <div className="ollie-card p-5">
          <BarChart3 className="h-5 w-5 text-[#22A06B] mb-2" />
          <p className="text-2xl font-extrabold text-[#17164B] dark:text-white">{coding?.accuracy_percent ?? 0}%</p>
          <p className="text-xs text-[#74748F]">Coding Accuracy</p>
        </div>
      </div>

      <div className="grid md:grid-cols-3 gap-5">
        <div className="ollie-card p-5 space-y-2 text-xs">
          <h3 className="text-sm font-bold text-[#17164B] dark:text-white">Study Room</h3>
          <p>PDFs Uploaded: <strong>{learning?.documents_uploaded ?? 0}</strong></p>
          <p>Quizzes Taken: <strong>{learning?.quizzes_taken ?? 0}</strong></p>
          <p>Lessons Completed: <strong>{learning?.lessons_completed ?? 0}</strong></p>
        </div>
        <div className="ollie-card p-5 space-y-2 text-xs">
          <h3 className="text-sm font-bold text-[#17164B] dark:text-white">CodeLab</h3>
          <p>Problems Solved: <strong>{coding?.problems_solved ?? 0}</strong></p>
          <p>Total Submissions: <strong>{coding?.total_submissions ?? 0}</strong></p>
          <p>Acceptance Rate: <strong>{coding?.accuracy_percent ?? 0}%</strong></p>
        </div>
        <div className="ollie-card p-5 space-y-2 text-xs">
          <h3 className="text-sm font-bold text-[#17164B] dark:text-white">Career & Projects</h3>
          <p>Aptitude Attempts: <strong>{career?.aptitude_attempts ?? 0}</strong></p>
          <p>Avg Aptitude Score: <strong>{career?.average_aptitude_score ?? 0}%</strong></p>
          <p>Projects Submitted: <strong>{career?.projects_submitted ?? 0}</strong></p>
          <p>Resumes Created: <strong>{career?.resumes_created ?? 0}</strong></p>
        </div>
      </div>
    </div>
  );
}
