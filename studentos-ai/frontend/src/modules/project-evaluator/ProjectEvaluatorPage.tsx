import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { FolderGit2, Sparkles, Upload } from 'lucide-react';
import { apiFetch } from '../../services/api';
import { OllieCompanion } from '../../components/ollie/OllieMascot';

interface ProjectItem {
  id: string;
  title: string;
  description: string;
  tech_stack: string[];
  github_url?: string | null;
  status: string;
  latest_score?: number | null;
}

interface ReviewReport {
  overall_score: number;
  summary: string;
  strengths: string[];
  weaknesses: string[];
  improvements: string[];
  viva_questions: string[];
  github_access_note?: string;
}

export function ProjectEvaluatorPage() {
  const qc = useQueryClient();
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [tech, setTech] = useState('');
  const [githubUrl, setGithubUrl] = useState('');
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  const { data: projects = [] } = useQuery({
    queryKey: ['projects'],
    queryFn: () => apiFetch<ProjectItem[]>('/projects'),
  });

  const { data: reportData } = useQuery({
    queryKey: ['project-report', selectedId],
    queryFn: () => apiFetch<{ report: ReviewReport | null }>(`/projects/${selectedId}/report`),
    enabled: Boolean(selectedId),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      apiFetch<ProjectItem>('/projects', {
        method: 'POST',
        body: JSON.stringify({
          title,
          description,
          tech_stack: tech.split(',').map((t) => t.trim()).filter(Boolean),
          github_url: githubUrl || undefined,
        }),
      }),
    onSuccess: (p) => {
      qc.invalidateQueries({ queryKey: ['projects'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      setTitle('');
      setDescription('');
      setTech('');
      setGithubUrl('');
      setSelectedId(p.id);
      setMsg('Project saved!');
    },
  });

  const reviewMutation = useMutation({
    mutationFn: (id: string) => apiFetch(`/projects/${id}/review`, { method: 'POST' }),
    onSuccess: (_res, id) => {
      qc.invalidateQueries({ queryKey: ['projects'] });
      qc.invalidateQueries({ queryKey: ['project-report', id] });
      setMsg('Evaluation complete!');
    },
    onError: (err) => setMsg(err instanceof Error ? err.message : 'Review unavailable'),
  });

  const uploadFile = useMutation({
    mutationFn: async ({ id, file }: { id: string; file: File }) => {
      const fd = new FormData();
      fd.append('file', file);
      return apiFetch(`/projects/${id}/files`, { method: 'POST', body: fd });
    },
    onSuccess: () => setMsg('Project file uploaded to private storage!'),
    onError: (err) => setMsg(err instanceof Error ? err.message : 'Upload failed'),
  });

  const report = reportData?.report;

  return (
    <div className="space-y-6">
      <OllieCompanion
        compact
        message="Show me what you've built! I'll help evaluate architecture, security, viva questions, and improvements."
      />
      {msg && <div className="rounded-xl bg-[#EAE6FF] px-4 py-2 text-xs text-[#17164B]">{msg}</div>}

      <div className="grid lg:grid-cols-12 gap-6">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            createMutation.mutate();
          }}
          className="lg:col-span-5 ollie-card p-5 space-y-3"
        >
          <h2 className="text-sm font-bold text-[#17164B] dark:text-white flex items-center gap-2">
            <FolderGit2 className="h-4 w-4 text-[#6546D8]" /> Submit Project
          </h2>
          <input required value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Project Title" className="w-full rounded-xl border border-[#d9d4fc] bg-[#F7F8FF] px-3 py-2 text-sm dark:bg-[#111230] dark:border-[#343875]" />
          <textarea required minLength={10} rows={4} value={description} onChange={(e) => setDescription(e.target.value)} placeholder="Problem statement, architecture, and key features..." className="w-full rounded-xl border border-[#d9d4fc] bg-[#F7F8FF] px-3 py-2 text-sm dark:bg-[#111230] dark:border-[#343875]" />
          <input value={tech} onChange={(e) => setTech(e.target.value)} placeholder="Tech stack (comma separated: React, FastAPI, PostgreSQL)" className="w-full rounded-xl border border-[#d9d4fc] bg-[#F7F8FF] px-3 py-2 text-xs dark:bg-[#111230] dark:border-[#343875]" />
          <input value={githubUrl} onChange={(e) => setGithubUrl(e.target.value)} placeholder="Optional GitHub repo URL" className="w-full rounded-xl border border-[#d9d4fc] bg-[#F7F8FF] px-3 py-2 text-xs dark:bg-[#111230] dark:border-[#343875]" />
          <button type="submit" disabled={createMutation.isPending} className="w-full rounded-xl bg-[#34218A] py-2.5 text-sm font-bold text-white hover:bg-[#6546D8]">
            {createMutation.isPending ? 'Saving...' : 'Save Project'}
          </button>
        </form>

        <div className="lg:col-span-7 space-y-4">
          {projects.length === 0 ? (
            <div className="ollie-card p-8 text-center text-xs text-[#74748F]">No projects submitted yet.</div>
          ) : (
            projects.map((p) => (
              <div key={p.id} className="ollie-card p-5 space-y-3">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <h3 className="text-base font-bold text-[#17164B] dark:text-white">{p.title}</h3>
                    <p className="text-xs text-[#74748F] mt-1">{p.description}</p>
                    <div className="flex flex-wrap gap-1.5 mt-2">
                      {p.tech_stack.map((t) => (
                        <span key={t} className="rounded-full bg-[#DCEBFF] px-2.5 py-0.5 text-[11px] font-semibold text-[#17164B]">{t}</span>
                      ))}
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <label className="cursor-pointer inline-flex items-center gap-1 rounded-xl border border-[#d9d4fc] px-3 py-1.5 text-xs font-semibold hover:bg-[#EAE6FF]">
                      <Upload className="h-3.5 w-3.5" /> File
                      <input type="file" className="hidden" onChange={(e) => { const f = e.target.files?.[0]; if (f) uploadFile.mutate({ id: p.id, file: f }); }} />
                    </label>
                    <button
                      onClick={() => { setSelectedId(p.id); reviewMutation.mutate(p.id); }}
                      disabled={reviewMutation.isPending}
                      className="inline-flex items-center gap-1 rounded-xl bg-[#FFC247] px-3 py-1.5 text-xs font-bold text-[#17164B]"
                    >
                      <Sparkles className="h-3.5 w-3.5" /> Evaluate
                    </button>
                    <button
                      onClick={() => setSelectedId(p.id)}
                      className="rounded-xl border border-[#d9d4fc] px-3 py-1.5 text-xs font-semibold"
                    >
                      Report
                    </button>
                  </div>
                </div>

                {selectedId === p.id && report && (
                  <div className="border-t border-[#e6e4fa] pt-3 space-y-2 text-xs dark:border-[#2b2d63]">
                    <p className="font-bold text-[#22A06B]">Overall Score: {report.overall_score}/10</p>
                    <p>{report.summary}</p>
                    {report.github_access_note && <p className="italic text-[#74748F]">{report.github_access_note}</p>}
                    {report.viva_questions.length > 0 && (
                      <div>
                        <strong>Suggested Viva Questions:</strong>
                        <ul className="list-disc pl-5 mt-1 space-y-0.5">
                          {report.viva_questions.map((q, i) => <li key={i}>{q}</li>)}
                        </ul>
                      </div>
                    )}
                  </div>
                )}
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
