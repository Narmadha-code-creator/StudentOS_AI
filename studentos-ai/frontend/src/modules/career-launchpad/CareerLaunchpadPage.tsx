import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Briefcase, FileText, MessageSquare, Printer } from 'lucide-react';
import { apiFetch } from '../../services/api';
import { OllieCompanion } from '../../components/ollie/OllieMascot';

export function CareerLaunchpadPage() {
  const qc = useQueryClient();
  const [tab, setTab] = useState<'aptitude' | 'interviews' | 'resume' | 'internships'>('aptitude');
  const [aptAnswers, setAptAnswers] = useState<Record<string, number>>({});
  const [aptResult, setAptResult] = useState<{ score: number; total_questions: number; percentage: number } | null>(null);
  const [mockId, setMockId] = useState<string | null>(null);
  const [transcript, setTranscript] = useState<Array<{ role: string; content: string }>>([]);
  const [reply, setReply] = useState('');
  const [resumeTitle, setResumeTitle] = useState('Software Engineering Resume');
  const [resumeName, setResumeName] = useState('');
  const [resumeEmail, setResumeEmail] = useState('');
  const [resumeSkills, setResumeSkills] = useState('');
  const [resumeSummary, setResumeSummary] = useState('');
  const [resumeMsg, setResumeMsg] = useState<string | null>(null);

  const { data: aptData } = useQuery({
    queryKey: ['aptitude-qs'],
    queryFn: () => apiFetch<{ questions: Array<{ id: string; category_slug: string; prompt: string; options: string[] }> }>('/aptitude/questions', { skipAuth: true }),
  });

  const { data: internships } = useQuery({
    queryKey: ['internships'],
    queryFn: () => apiFetch<{ listings: Array<{ id: string; company: string; role: string; location: string; source_url: string; last_verified_date: string }>; note: string }>('/internships'),
    enabled: tab === 'internships',
  });

  const aptSubmit = useMutation({
    mutationFn: () => apiFetch<{ score: number; total_questions: number; percentage: number }>('/aptitude/submit', {
      method: 'POST',
      body: JSON.stringify({ category_slug: 'all', answers: aptAnswers }),
    }),
    onSuccess: (res) => {
      setAptResult(res);
      qc.invalidateQueries({ queryKey: ['dashboard'] });
    },
  });

  const startMock = useMutation({
    mutationFn: () => apiFetch<{ id: string; transcript: Array<{ role: string; content: string }> }>('/interviews/mock', {
      method: 'POST',
      body: JSON.stringify({ interview_type: 'technical', target_role: 'Software Engineer' }),
    }),
    onSuccess: (res) => {
      setMockId(res.id);
      setTranscript(res.transcript);
    },
  });

  const sendMock = useMutation({
    mutationFn: (answer: string) => apiFetch<{ transcript: Array<{ role: string; content: string }> }>(`/interviews/${mockId}/respond`, {
      method: 'POST',
      body: JSON.stringify({ answer }),
    }),
    onSuccess: (res) => {
      setTranscript(res.transcript);
      setReply('');
    },
  });

  const saveResume = useMutation({
    mutationFn: () => apiFetch('/resumes', {
      method: 'POST',
      body: JSON.stringify({
        title: resumeTitle,
        contact_json: { name: resumeName, email: resumeEmail },
        summary: resumeSummary,
        skills_json: resumeSkills.split(',').map((s) => s.trim()).filter(Boolean),
      }),
    }),
    onSuccess: () => setResumeMsg('Resume saved to your profile! Click Print / Save PDF to export.'),
  });

  return (
    <div className="space-y-6">
      <OllieCompanion
        compact
        message="Let's prepare for your future! Practise aptitude, run mock interviews, and build an honest, clean resume."
      />

      <div className="flex flex-wrap gap-2 no-print">
        {[
          { id: 'aptitude', label: 'Aptitude' },
          { id: 'interviews', label: 'Mock Interviews', icon: MessageSquare },
          { id: 'resume', label: 'Resume Builder', icon: FileText },
          { id: 'internships', label: 'Verified Internships', icon: Briefcase },
        ].map(({ id, label }) => (
          <button
            key={id}
            onClick={() => setTab(id as typeof tab)}
            className={`rounded-xl px-4 py-2 text-sm font-semibold transition ${
              tab === id ? 'bg-[#34218A] text-white' : 'bg-white border border-[#e6e4fa] dark:bg-[#17183c] dark:border-[#2b2d63]'
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {tab === 'aptitude' && (
        <div className="ollie-card p-6 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-bold text-[#17164B] dark:text-white">Aptitude Practice Set</h2>
            {aptResult && (
              <span className="rounded-full bg-[#22A06B]/15 px-3 py-1 text-xs font-bold text-[#156945]">
                Score: {aptResult.score}/{aptResult.total_questions} ({aptResult.percentage}%)
              </span>
            )}
          </div>
          {(aptData?.questions || []).map((q, idx) => (
            <div key={q.id} className="space-y-2 border-t border-[#f0eeff] pt-3 dark:border-[#2b2d63]">
              <p className="text-sm font-semibold">
                {idx + 1}. {q.prompt} <span className="text-[11px] uppercase text-[#6546D8] ml-1">{q.category_slug}</span>
              </p>
              <div className="grid sm:grid-cols-2 gap-2">
                {q.options.map((opt, oi) => (
                  <button
                    key={oi}
                    onClick={() => setAptAnswers((p) => ({ ...p, [q.id]: oi }))}
                    className={`text-left rounded-xl border px-3 py-2 text-xs ${
                      aptAnswers[q.id] === oi ? 'border-[#6546D8] bg-[#EAE6FF] font-semibold text-[#17164B]' : 'border-[#e6e4fa] dark:border-[#2b2d63]'
                    }`}
                  >
                    {opt}
                  </button>
                ))}
              </div>
            </div>
          ))}
          <button
            onClick={() => aptSubmit.mutate()}
            disabled={Object.keys(aptAnswers).length === 0 || aptSubmit.isPending}
            className="rounded-xl bg-[#34218A] px-5 py-2.5 text-sm font-bold text-white disabled:opacity-50"
          >
            Submit Answers
          </button>
        </div>
      )}

      {tab === 'interviews' && (
        <div className="ollie-card p-6 space-y-4">
          {!mockId ? (
            <div className="text-center py-6 space-y-3">
              <p className="text-sm text-[#74748F]">Start a technical mock interview session with Ollie.</p>
              <button onClick={() => startMock.mutate()} className="rounded-xl bg-[#34218A] px-5 py-2.5 text-sm font-bold text-white">
                Start Mock Interview
              </button>
            </div>
          ) : (
            <>
              <div className="space-y-3">
                {transcript.map((m, i) => (
                  <div key={i} className={`rounded-2xl px-4 py-3 text-sm ${m.role === 'student' ? 'bg-[#34218A] text-white ml-12' : 'bg-[#EAE6FF] text-[#17164B] mr-12'}`}>
                    {m.content}
                  </div>
                ))}
              </div>
              <form onSubmit={(e) => { e.preventDefault(); if (reply.trim()) sendMock.mutate(reply.trim()); }} className="flex gap-2">
                <input value={reply} onChange={(e) => setReply(e.target.value)} placeholder="Type your answer..." className="flex-1 rounded-xl border border-[#d9d4fc] px-3 py-2 text-sm dark:bg-[#111230] dark:border-[#343875]" />
                <button type="submit" className="rounded-xl bg-[#22A06B] px-4 py-2 text-sm font-bold text-white">Send</button>
              </form>
            </>
          )}
        </div>
      )}

      {tab === 'resume' && (
        <div className="grid lg:grid-cols-2 gap-6">
          <div className="ollie-card p-5 space-y-3 no-print">
            <h2 className="text-sm font-bold text-[#17164B] dark:text-white">Honest Resume Builder</h2>
            {resumeMsg && <p className="text-xs text-[#22A06B] font-semibold">{resumeMsg}</p>}
            <input value={resumeTitle} onChange={(e) => setResumeTitle(e.target.value)} placeholder="Resume Title" className="w-full rounded-xl border border-[#d9d4fc] px-3 py-2 text-xs dark:bg-[#111230]" />
            <input value={resumeName} onChange={(e) => setResumeName(e.target.value)} placeholder="Your Full Name" className="w-full rounded-xl border border-[#d9d4fc] px-3 py-2 text-xs dark:bg-[#111230]" />
            <input value={resumeEmail} onChange={(e) => setResumeEmail(e.target.value)} placeholder="Your Email" className="w-full rounded-xl border border-[#d9d4fc] px-3 py-2 text-xs dark:bg-[#111230]" />
            <textarea rows={3} value={resumeSummary} onChange={(e) => setResumeSummary(e.target.value)} placeholder="Brief authentic summary..." className="w-full rounded-xl border border-[#d9d4fc] px-3 py-2 text-xs dark:bg-[#111230]" />
            <input value={resumeSkills} onChange={(e) => setResumeSkills(e.target.value)} placeholder="Verified skills (comma separated)" className="w-full rounded-xl border border-[#d9d4fc] px-3 py-2 text-xs dark:bg-[#111230]" />
            <div className="flex gap-2">
              <button onClick={() => saveResume.mutate()} className="rounded-xl bg-[#34218A] px-4 py-2 text-xs font-bold text-white">Save Resume</button>
              <button onClick={() => window.print()} className="inline-flex items-center gap-1 rounded-xl border border-[#d9d4fc] px-4 py-2 text-xs font-semibold">
                <Printer className="h-3.5 w-3.5" /> Print / PDF
              </button>
            </div>
          </div>

          <div className="ollie-card p-6 bg-white text-[#202044] space-y-3">
            <h3 className="text-xl font-extrabold text-[#17164B]">{resumeName || 'Your Name'}</h3>
            <p className="text-xs text-[#74748F]">{resumeEmail || 'email@college.edu'}</p>
            {resumeSummary && <p className="text-xs leading-relaxed border-t pt-2">{resumeSummary}</p>}
            {resumeSkills && (
              <div className="border-t pt-2">
                <h4 className="text-[11px] font-bold uppercase text-[#34218A] mb-1">Skills</h4>
                <div className="flex flex-wrap gap-1.5">
                  {resumeSkills.split(',').map((s) => s.trim()).filter(Boolean).map((s) => (
                    <span key={s} className="rounded bg-[#EAE6FF] px-2 py-0.5 text-[11px] font-medium">{s}</span>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {tab === 'internships' && (
        <div className="ollie-card p-6 space-y-3">
          <h2 className="text-sm font-bold text-[#17164B] dark:text-white">Verified Internship Discovery</h2>
          <p className="text-xs text-[#74748F]">{internships?.note || 'Only admin-verified real opportunities appear here.'}</p>
          {!internships || internships.listings.length === 0 ? (
            <div className="rounded-xl border border-dashed border-[#c9c3f5] p-6 text-center text-xs text-[#74748F]">
              No active verified internships have been added by an admin yet. StudentOS AI never invents fake openings.
            </div>
          ) : (
            internships.listings.map((item) => (
              <div key={item.id} className="rounded-xl border border-[#e6e4fa] p-4 flex items-center justify-between gap-3">
                <div>
                  <p className="text-sm font-bold text-[#17164B] dark:text-white">{item.role} — {item.company}</p>
                  <p className="text-xs text-[#74748F]">{item.location} · Verified {item.last_verified_date}</p>
                </div>
                <a href={item.source_url} target="_blank" rel="noreferrer" className="rounded-xl bg-[#34218A] px-3 py-1.5 text-xs font-bold text-white">
                  Official Link
                </a>
              </div>
            ))
          )}
        </div>
      )}
    </div>
  );
}
