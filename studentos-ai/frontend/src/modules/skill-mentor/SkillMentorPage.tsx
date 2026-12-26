import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CheckCircle2, Compass, Send, Sparkles, Target } from 'lucide-react';
import { apiFetch } from '../../services/api';
import { OllieCompanion } from '../../components/ollie/OllieMascot';

interface Assessment {
  id: string;
  title: string;
  description: string;
  questions: Array<{ id: string; prompt: string; options: string[]; skill_tag: string }>;
}

interface SkillProfile {
  skills: Array<{ id: string; skill_name: string; proficiency: number }>;
  strengths: string[];
  weaknesses: string[];
}

interface Roadmap {
  id: string;
  title: string;
  target_role: string;
  weekly_hours: number;
  completion_percent: number;
  tasks: Array<{ id: string; week_number: number; title: string; description: string; is_completed: boolean }>;
}

export function SkillMentorPage() {
  const qc = useQueryClient();
  const [answers, setAnswers] = useState<Record<string, number>>({});
  const [lastScore, setLastScore] = useState<number | null>(null);
  const [targetRole, setTargetRole] = useState('Full-Stack Software Engineer');
  const [weeklyHours, setWeeklyHours] = useState(10);
  const [mentorMsg, setMentorMsg] = useState('');
  const [mentorLog, setMentorLog] = useState<Array<{ role: 'user' | 'mentor'; text: string }>>([]);

  const { data: assessments = [] } = useQuery({
    queryKey: ['skill-assessments'],
    queryFn: () => apiFetch<Assessment[]>('/skills/assessments', { skipAuth: true }),
  });

  const { data: profile } = useQuery({
    queryKey: ['skill-profile'],
    queryFn: () => apiFetch<SkillProfile>('/skills/profile'),
  });

  const { data: roadmaps = [] } = useQuery({
    queryKey: ['roadmaps'],
    queryFn: () => apiFetch<Roadmap[]>('/roadmaps'),
  });

  const submitAssessment = useMutation({
    mutationFn: (assessment_id: string) =>
      apiFetch<{ score_percent: number }>('/skills/assessments', {
        method: 'POST',
        body: JSON.stringify({ assessment_id, answers }),
      }),
    onSuccess: (res) => {
      setLastScore(res.score_percent);
      qc.invalidateQueries({ queryKey: ['skill-profile'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
    },
  });

  const genRoadmap = useMutation({
    mutationFn: () =>
      apiFetch('/roadmaps/generate', {
        method: 'POST',
        body: JSON.stringify({ target_role: targetRole, weekly_hours: weeklyHours }),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['roadmaps'] }),
  });

  const toggleTask = useMutation({
    mutationFn: ({ id, is_completed }: { id: string; is_completed: boolean }) =>
      apiFetch(`/roadmaps/tasks/${id}`, { method: 'PATCH', body: JSON.stringify({ is_completed }) }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['roadmaps'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
    },
  });

  const chatMutation = useMutation({
    mutationFn: (message: string) => apiFetch<{ reply: string }>('/mentor/chat', { method: 'POST', body: JSON.stringify({ message }) }),
    onSuccess: (res) => setMentorLog((p) => [...p, { role: 'mentor', text: res.reply }]),
    onError: (err) => setMentorLog((p) => [...p, { role: 'mentor', text: err instanceof Error ? err.message : 'Unavailable' }]),
  });

  const activeAssessment = assessments[0];

  return (
    <div className="space-y-6">
      <OllieCompanion
        compact
        message="Let's discover your strengths and build a personalized weekly roadmap based on your real assessment scores!"
      />

      <div className="grid lg:grid-cols-12 gap-6">
        <div className="lg:col-span-6 ollie-card p-5 space-y-4">
          <h2 className="text-sm font-bold text-[#17164B] dark:text-white flex items-center gap-2">
            <Target className="h-4 w-4 text-[#6546D8]" /> Skill Profile
          </h2>
          {!profile || profile.skills.length === 0 ? (
            <p className="text-xs text-[#74748F]">Take the diagnostic check below to populate your real skill profile.</p>
          ) : (
            <div className="space-y-3">
              {profile.skills.map((s) => (
                <div key={s.id}>
                  <div className="flex justify-between text-xs mb-1">
                    <span className="font-semibold">{s.skill_name}</span>
                    <span className="text-[#74748F]">{s.proficiency}%</span>
                  </div>
                  <div className="h-2 rounded-full bg-[#EAE6FF] overflow-hidden">
                    <div
                      className={`h-full rounded-full ${s.proficiency >= 70 ? 'bg-[#22A06B]' : 'bg-[#6546D8]'}`}
                      style={{ width: `${Math.min(100, s.proficiency)}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>
          )}

          {activeAssessment && (
            <div className="pt-4 border-t border-[#e6e4fa] space-y-3 dark:border-[#2b2d63]">
              <h3 className="text-sm font-bold text-[#17164B] dark:text-white">{activeAssessment.title}</h3>
              {activeAssessment.questions.map((q, idx) => (
                <div key={q.id} className="space-y-1.5">
                  <p className="text-xs font-semibold">
                    {idx + 1}. {q.prompt} <span className="text-[#74748F]">({q.skill_tag})</span>
                  </p>
                  <div className="grid sm:grid-cols-2 gap-1.5">
                    {q.options.map((opt, oi) => (
                      <button
                        key={oi}
                        type="button"
                        onClick={() => setAnswers((p) => ({ ...p, [q.id]: oi }))}
                        className={`text-left rounded-lg border px-2.5 py-1.5 text-xs ${
                          answers[q.id] === oi ? 'border-[#6546D8] bg-[#EAE6FF] font-semibold text-[#17164B]' : 'border-[#e6e4fa] dark:border-[#2b2d63]'
                        }`}
                      >
                        {opt}
                      </button>
                    ))}
                  </div>
                </div>
              ))}
              <div className="flex items-center gap-3">
                <button
                  onClick={() => submitAssessment.mutate(activeAssessment.id)}
                  disabled={submitAssessment.isPending}
                  className="rounded-xl bg-[#34218A] px-4 py-2 text-xs font-bold text-white hover:bg-[#6546D8]"
                >
                  Submit Assessment
                </button>
                {lastScore !== null && (
                  <span className="text-xs font-bold text-[#22A06B]">Saved! Score: {lastScore}%</span>
                )}
              </div>
            </div>
          )}
        </div>

        <div className="lg:col-span-6 space-y-5">
          <div className="ollie-card p-5 space-y-4">
            <h2 className="text-sm font-bold text-[#17164B] dark:text-white flex items-center gap-2">
              <Compass className="h-4 w-4 text-[#6546D8]" /> Personalized Roadmap
            </h2>
            <div className="flex flex-wrap gap-2">
              <input
                value={targetRole}
                onChange={(e) => setTargetRole(e.target.value)}
                placeholder="Target role..."
                className="flex-1 min-w-[160px] rounded-xl border border-[#d9d4fc] bg-[#F7F8FF] px-3 py-2 text-xs dark:bg-[#111230] dark:border-[#343875]"
              />
              <input
                type="number"
                min={2}
                max={40}
                value={weeklyHours}
                onChange={(e) => setWeeklyHours(Number(e.target.value))}
                className="w-20 rounded-xl border border-[#d9d4fc] bg-[#F7F8FF] px-3 py-2 text-xs dark:bg-[#111230] dark:border-[#343875]"
                title="Weekly study hours"
              />
              <button
                onClick={() => genRoadmap.mutate()}
                disabled={genRoadmap.isPending}
                className="rounded-xl bg-[#FFC247] px-4 py-2 text-xs font-bold text-[#17164B] hover:opacity-90"
              >
                {genRoadmap.isPending ? 'Building...' : 'Generate Plan'}
              </button>
            </div>

            {roadmaps.map((rm) => (
              <div key={rm.id} className="rounded-xl border border-[#e6e4fa] p-3.5 space-y-2.5 dark:border-[#2b2d63]">
                <div className="flex items-center justify-between">
                  <h3 className="text-xs font-bold text-[#17164B] dark:text-white">{rm.title}</h3>
                  <span className="text-[11px] font-bold text-[#22A06B]">{rm.completion_percent}%</span>
                </div>
                <ul className="space-y-1.5">
                  {rm.tasks.map((t) => (
                    <li key={t.id} className="flex items-start gap-2 text-xs">
                      <button
                        onClick={() => toggleTask.mutate({ id: t.id, is_completed: !t.is_completed })}
                        className={`mt-0.5 h-4 w-4 rounded flex items-center justify-center border shrink-0 ${
                          t.is_completed ? 'bg-[#22A06B] border-[#22A06B] text-white' : 'border-[#c9c3f5]'
                        }`}
                      >
                        {t.is_completed && <CheckCircle2 className="h-3 w-3" />}
                      </button>
                      <span className={t.is_completed ? 'line-through text-[#74748F]' : ''}>
                        <strong>W{t.week_number}:</strong> {t.title}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>

          <div className="ollie-card p-5 space-y-3">
            <h3 className="text-sm font-bold text-[#17164B] dark:text-white flex items-center gap-1.5">
              <Sparkles className="h-4 w-4 text-[#6546D8]" /> Mentor Chat
            </h3>
            <div className="max-h-40 overflow-y-auto space-y-2 text-xs">
              {mentorLog.map((m, i) => (
                <div key={i} className={`rounded-xl px-3 py-2 ${m.role === 'user' ? 'bg-[#34218A] text-white ml-8' : 'bg-[#EAE6FF] text-[#17164B] mr-8'}`}>
                  {m.text}
                </div>
              ))}
            </div>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (!mentorMsg.trim()) return;
                setMentorLog((p) => [...p, { role: 'user', text: mentorMsg.trim() }]);
                chatMutation.mutate(mentorMsg.trim());
                setMentorMsg('');
              }}
              className="flex gap-2"
            >
              <input
                value={mentorMsg}
                onChange={(e) => setMentorMsg(e.target.value)}
                placeholder="Ask your Skill Mentor..."
                className="flex-1 rounded-xl border border-[#d9d4fc] bg-[#F7F8FF] px-3 py-2 text-xs dark:bg-[#111230] dark:border-[#343875]"
              />
              <button type="submit" className="rounded-xl bg-[#34218A] px-3 py-2 text-white">
                <Send className="h-3.5 w-3.5" />
              </button>
            </form>
          </div>
        </div>
      </div>
    </div>
  );
}
