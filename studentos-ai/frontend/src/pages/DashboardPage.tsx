import React from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import {
  AlertCircle,
  BookOpen,
  Briefcase,
  Code2,
  Compass,
  Flame,
  FolderGit2,
  Globe,
  Trophy,
} from 'lucide-react';
import { apiFetch } from '../services/api';
import { OllieCompanion } from '../components/ollie/OllieMascot';

interface DashboardData {
  profile: { full_name: string; college?: string | null; target_role?: string | null };
  stats: {
    documents_uploaded: number;
    quizzes_completed: number;
    lessons_completed: number;
    problems_solved: number;
    projects_submitted: number;
    aptitude_attempts: number;
    roadmap_tasks_completed: number;
    roadmap_tasks_total: number;
    current_streak: number;
    longest_streak: number;
    portfolio_public: boolean;
    portfolio_slug?: string | null;
  };
  recent_activity: Array<{ id: string; module: string; activity_type: string; activity_date: string; points: number }>;
  achievements: Array<{ code: string; title: string; description: string }>;
  integrations: { ai_configured: boolean; compiler_configured: boolean };
}

export function DashboardPage() {
  const { data, isLoading, error } = useQuery({
    queryKey: ['dashboard'],
    queryFn: () => apiFetch<DashboardData>('/dashboard'),
  });

  if (isLoading) {
    return <div className="ollie-card p-8 text-sm text-[#74748F]">Loading your StudentOS dashboard...</div>;
  }

  if (error || !data) {
    return (
      <div className="space-y-4">
        <OllieCompanion
          message="I couldn't load your dashboard data from FastAPI yet. Make sure the backend server and DATABASE_URL are running."
          pose="confused"
        />
        <div className="ollie-card p-6 flex items-start gap-3 text-sm text-[#a1223a] border-[#E85D75]/40">
          <AlertCircle className="h-5 w-5 shrink-0 text-[#E85D75]" />
          <span>{error instanceof Error ? error.message : 'Unable to connect to backend API.'}</span>
        </div>
      </div>
    );
  }

  const { profile, stats, integrations } = data;
  const kpis = [
    { label: 'Study PDFs', value: stats.documents_uploaded, icon: BookOpen, to: '/study-room', color: 'text-[#34218A] bg-[#EAE6FF]' },
    { label: 'Lessons Done', value: stats.lessons_completed, icon: Code2, to: '/codelab', color: 'text-[#0a7a93] bg-[#DCEBFF]' },
    { label: 'Problems Solved', value: stats.problems_solved, icon: Trophy, to: '/codelab', color: 'text-[#156945] bg-[#d8f5e8]' },
    { label: 'Day Streak', value: stats.current_streak, icon: Flame, to: '/analytics', color: 'text-[#9e6900] bg-[#FFF7E9]' },
  ];

  const quickLinks = [
    { to: '/study-room', label: 'AI Study Room', desc: 'Upload PDFs & chat with citations', icon: BookOpen },
    { to: '/codelab', label: 'CodeLab', desc: 'Tutorials, compiler & coding judge', icon: Code2 },
    { to: '/skill-mentor', label: 'AI Skill Mentor', desc: 'Assess skills & weekly roadmap', icon: Compass },
    { to: '/project-evaluator', label: 'Project Evaluator', desc: 'Get viva & architecture reviews', icon: FolderGit2 },
    { to: '/career-launchpad', label: 'Career Launchpad', desc: 'Aptitude, interviews & resume', icon: Briefcase },
    { to: '/portfolio', label: 'My Portfolio', desc: stats.portfolio_public ? 'Live & public' : 'Private draft', icon: Globe },
  ];

  return (
    <div className="space-y-6">
      <OllieCompanion
        message={`Hey ${profile.full_name}! Ready to make progress today? Every real lesson, quiz, and project updates your unified profile.`}
        action={{ label: 'Continue in AI Study Room', to: '/study-room' }}
      />

      {(!integrations.ai_configured || !integrations.compiler_configured) && (
        <div className="rounded-2xl border border-[#F4B740]/50 bg-[#FFF7E9] px-4 py-3 text-xs text-[#694800] flex flex-wrap gap-2 items-center">
          <AlertCircle className="h-4 w-4 text-[#F4B740] shrink-0" />
          <span>
            <strong>Optional keys pending in backend/.env:</strong>{' '}
            {!integrations.ai_configured && 'AI_PROVIDER / AI_PROVIDER_API_KEY (for AI chat, quizzes & reviews). '}
            {!integrations.compiler_configured && 'COMPILER_API_KEY (for OnlineCompiler.io remote execution).'}
          </span>
        </div>
      )}

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {kpis.map(({ label, value, icon: Icon, to, color }) => (
          <Link key={label} to={to} className="ollie-card p-5 hover:border-[#6546D8]/40 transition">
            <div className={`h-10 w-10 rounded-xl flex items-center justify-center ${color} mb-3`}>
              <Icon className="h-5 w-5" />
            </div>
            <p className="text-2xl font-extrabold text-[#17164B] dark:text-white">{value}</p>
            <p className="text-xs font-medium text-[#74748F] mt-0.5">{label}</p>
          </Link>
        ))}
      </div>

      <div className="grid lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 grid sm:grid-cols-2 gap-4">
          {quickLinks.map(({ to, label, desc, icon: Icon }) => (
            <Link key={to} to={to} className="ollie-card p-5 flex items-start gap-3.5 hover:border-[#6546D8]/50 transition">
              <div className="h-10 w-10 rounded-xl bg-[#EAE6FF] text-[#34218A] flex items-center justify-center shrink-0">
                <Icon className="h-5 w-5" />
              </div>
              <div>
                <h3 className="text-sm font-bold text-[#17164B] dark:text-white">{label}</h3>
                <p className="text-xs text-[#74748F] mt-1">{desc}</p>
              </div>
            </Link>
          ))}
        </div>

        <div className="ollie-card p-5 space-y-4">
          <h2 className="text-sm font-bold text-[#17164B] dark:text-white">Recent Activity</h2>
          {data.recent_activity.length === 0 ? (
            <p className="text-xs text-[#74748F] leading-relaxed">
              No activity recorded yet. Upload a PDF, complete a CodeLab lesson, or take a skill assessment to see real progress here.
            </p>
          ) : (
            <ul className="space-y-2.5">
              {data.recent_activity.map((a) => (
                <li key={a.id} className="flex items-center justify-between text-xs border-b border-[#f0eeff] dark:border-[#2b2d63] pb-2">
                  <div>
                    <p className="font-semibold text-[#17164B] dark:text-white capitalize">{a.activity_type.replace(/_/g, ' ')}</p>
                    <p className="text-[#74748F] text-[11px]">{a.module} · {a.activity_date}</p>
                  </div>
                  <span className="rounded-full bg-[#EAE6FF] px-2 py-0.5 text-[11px] font-bold text-[#34218A]">
                    +{a.points} XP
                  </span>
                </li>
              ))}
            </ul>
          )}

          {data.achievements.length > 0 && (
            <div className="pt-2 border-t border-[#f0eeff] dark:border-[#2b2d63]">
              <h3 className="text-xs font-bold text-[#17164B] dark:text-white mb-2">Unlocked Achievements</h3>
              <div className="flex flex-wrap gap-1.5">
                {data.achievements.map((ac) => (
                  <span
                    key={ac.code}
                    title={ac.description}
                    className="rounded-full bg-[#FFC247]/25 px-2.5 py-1 text-[11px] font-semibold text-[#694800] dark:text-[#FFC247]"
                  >
                    🏆 {ac.title}
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
