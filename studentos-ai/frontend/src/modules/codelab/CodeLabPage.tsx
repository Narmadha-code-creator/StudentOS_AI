import React, { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import CodeMirror from '@uiw/react-codemirror';
import { python } from '@codemirror/lang-python';
import { javascript } from '@codemirror/lang-javascript';
import { cpp } from '@codemirror/lang-cpp';
import { java } from '@codemirror/lang-java';
import { sql } from '@codemirror/lang-sql';
import { html } from '@codemirror/lang-html';
import { css } from '@codemirror/lang-css';
import { AlertCircle, BookOpen, CheckCircle2, Code2, Play, RotateCcw, Send, Sparkles, Terminal } from 'lucide-react';
import { apiFetch } from '../../services/api';
import { OllieCompanion } from '../../components/ollie/OllieMascot';

interface LangItem {
  slug: string;
  name: string;
  starter_code: string;
  supports_remote_run: boolean;
}

interface CourseItem {
  id: string;
  title: string;
  language_slug: string;
  level: string;
  lesson_count: number;
  completed_count: number;
}

interface CourseDetail {
  id: string;
  title: string;
  modules: Array<{
    id: string;
    title: string;
    lessons: Array<{ id: string; title: string; completed: boolean }>;
  }>;
}

interface LessonDetail {
  id: string;
  title: string;
  explanation: string;
  objectives: string[];
  syntax?: string;
  code_example?: string;
  expected_output?: string;
  common_mistakes: string[];
  exercise_prompt?: string;
  completed: boolean;
}

interface ProblemSummary {
  id: string;
  title: string;
  topic: string;
  difficulty: string;
  status: string;
}

interface ProblemDetail {
  id: string;
  title: string;
  description: string;
  input_format: string;
  output_format: string;
  constraints: string;
  hints: string[];
  starter_code: Record<string, string>;
  sample_cases: Array<{ input: string; expected_output: string; explanation?: string }>;
  hidden_test_count: number;
}

export function CodeLabPage() {
  const qc = useQueryClient();
  const [tab, setTab] = useState<'compiler' | 'tutorials' | 'arena'>('compiler');
  const [lang, setLang] = useState('python');
  const [code, setCode] = useState('print("Hello from StudentOS AI!")\n');
  const [stdin, setStdin] = useState('');
  const [output, setOutput] = useState<{ status: string; stdout?: string; stderr?: string; provider?: string } | null>(null);
  const [mentorReply, setMentorReply] = useState<string | null>(null);
  const [selectedCourseId, setSelectedCourseId] = useState<string | null>(null);
  const [selectedLessonId, setSelectedLessonId] = useState<string | null>(null);
  const [selectedProblemId, setSelectedProblemId] = useState<string | null>(null);

  const { data: langData } = useQuery({
    queryKey: ['languages'],
    queryFn: () => apiFetch<{ compiler: { configured: boolean; provider: string; note?: string }; languages: LangItem[] }>('/languages', { skipAuth: true }),
  });

  const { data: courses = [] } = useQuery({
    queryKey: ['courses'],
    queryFn: () => apiFetch<CourseItem[]>('/courses'),
  });

  const { data: courseDetail } = useQuery({
    queryKey: ['course', selectedCourseId],
    queryFn: () => apiFetch<CourseDetail>(`/courses/${selectedCourseId}`),
    enabled: Boolean(selectedCourseId),
  });

  const { data: lesson } = useQuery({
    queryKey: ['lesson', selectedLessonId],
    queryFn: () => apiFetch<LessonDetail>(`/lessons/${selectedLessonId}`),
    enabled: Boolean(selectedLessonId),
  });

  const { data: problems = [] } = useQuery({
    queryKey: ['problems'],
    queryFn: () => apiFetch<ProblemSummary[]>('/problems'),
  });

  const { data: problem } = useQuery({
    queryKey: ['problem', selectedProblemId],
    queryFn: () => apiFetch<ProblemDetail>(`/problems/${selectedProblemId}`),
    enabled: Boolean(selectedProblemId),
  });

  const extensions = useMemo(() => {
    switch (lang) {
      case 'python': return [python()];
      case 'javascript': return [javascript()];
      case 'c':
      case 'cpp': return [cpp()];
      case 'java': return [java()];
      case 'sql': return [sql()];
      case 'html': return [html()];
      case 'css': return [css()];
      default: return [];
    }
  }, [lang]);

  const runMutation = useMutation({
    mutationFn: () =>
      apiFetch<{ status: string; stdout: string; stderr: string; provider: string }>('/code/run', {
        method: 'POST',
        body: JSON.stringify({ language: lang, code, stdin }),
      }),
    onSuccess: (res) => setOutput(res),
    onError: (err) => setOutput({ status: 'Unavailable', stderr: err instanceof Error ? err.message : 'Error' }),
  });

  const submitMutation = useMutation({
    mutationFn: () =>
      apiFetch<{ verdict: string; passed_tests: number; total_tests: number; stderr: string }>('/code/submit', {
        method: 'POST',
        body: JSON.stringify({ problem_id: selectedProblemId, language: lang, code }),
      }),
    onSuccess: (res) => {
      setOutput({
        status: `${res.verdict} (${res.passed_tests}/${res.total_tests} tests passed)`,
        stderr: res.stderr,
      });
      qc.invalidateQueries({ queryKey: ['problems'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
    },
    onError: (err) => setOutput({ status: 'Unavailable', stderr: err instanceof Error ? err.message : 'Error' }),
  });

  const completeLessonMutation = useMutation({
    mutationFn: (id: string) => apiFetch(`/lessons/${id}/complete`, { method: 'POST' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['courses'] });
      qc.invalidateQueries({ queryKey: ['course', selectedCourseId] });
      qc.invalidateQueries({ queryKey: ['lesson', selectedLessonId] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
    },
  });

  const mentorMutation = useMutation({
    mutationFn: (mode: 'hint' | 'debug' | 'explain' | 'complexity') =>
      apiFetch<{ response: string }>('/ai/debug', {
        method: 'POST',
        body: JSON.stringify({ language: lang, code, error_output: output?.stderr || '', mode }),
      }),
    onSuccess: (res) => setMentorReply(res.response),
    onError: (err) => setMentorReply(err instanceof Error ? err.message : 'AI Mentor unavailable'),
  });

  const handleLanguageChange = (next: string) => {
    setLang(next);
    const found = langData?.languages.find((l) => l.slug === next);
    if (found && tab === 'compiler') setCode(found.starter_code);
  };

  return (
    <div className="space-y-6">
      <OllieCompanion
        compact
        message="Let's code, practise, and debug together! Code runs only inside isolated remote sandboxes — never on your API server."
      />

      <div className="flex flex-wrap gap-2">
        {[
          { id: 'compiler', label: 'Online Compiler', icon: Terminal },
          { id: 'tutorials', label: 'Tutorials & Courses', icon: BookOpen },
          { id: 'arena', label: 'Practice Arena', icon: Code2 },
        ].map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            onClick={() => setTab(id as typeof tab)}
            className={`inline-flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold transition ${
              tab === id
                ? 'bg-[#34218A] text-white shadow'
                : 'bg-white border border-[#e6e4fa] text-[#17164B] hover:bg-[#EAE6FF] dark:bg-[#17183c] dark:text-white dark:border-[#2b2d63]'
            }`}
          >
            <Icon className="h-4 w-4" /> {label}
          </button>
        ))}
      </div>

      {langData && !langData.compiler.configured && tab !== 'tutorials' && (
        <div className="rounded-xl border border-[#F4B740]/50 bg-[#FFF7E9] px-4 py-2.5 text-xs text-[#694800] flex items-center gap-2">
          <AlertCircle className="h-4 w-4 text-[#F4B740] shrink-0" />
          <span>{langData.compiler.note}</span>
        </div>
      )}

      {tab === 'tutorials' && (
        <div className="grid lg:grid-cols-12 gap-6">
          <div className="lg:col-span-4 space-y-3">
            {courses.map((c) => (
              <button
                key={c.id}
                onClick={() => { setSelectedCourseId(c.id); setSelectedLessonId(null); }}
                className={`w-full text-left ollie-card p-4 transition ${
                  selectedCourseId === c.id ? 'border-[#6546D8] ring-1 ring-[#6546D8]' : ''
                }`}
              >
                <span className="text-[10px] font-bold uppercase tracking-wider text-[#6546D8]">{c.language_slug} · {c.level}</span>
                <h3 className="text-sm font-bold text-[#17164B] dark:text-white mt-0.5">{c.title}</h3>
                <p className="text-xs text-[#74748F] mt-1">{c.completed_count}/{c.lesson_count} lessons completed</p>
              </button>
            ))}

            {courseDetail && (
              <div className="ollie-card p-4 space-y-2">
                <h4 className="text-xs font-bold uppercase text-[#74748F]">Lessons</h4>
                {courseDetail.modules.flatMap((m) => m.lessons).map((l) => (
                  <button
                    key={l.id}
                    onClick={() => setSelectedLessonId(l.id)}
                    className={`w-full flex items-center justify-between rounded-lg px-3 py-2 text-left text-xs ${
                      selectedLessonId === l.id ? 'bg-[#EAE6FF] font-bold text-[#17164B]' : 'hover:bg-[#F7F8FF]'
                    }`}
                  >
                    <span>{l.title}</span>
                    {l.completed && <CheckCircle2 className="h-3.5 w-3.5 text-[#22A06B]" />}
                  </button>
                ))}
              </div>
            )}
          </div>

          <div className="lg:col-span-8 ollie-card p-6">
            {!lesson ? (
              <p className="text-sm text-[#74748F]">Select a course and lesson to start learning.</p>
            ) : (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="text-xl font-extrabold text-[#17164B] dark:text-white">{lesson.title}</h2>
                  <button
                    onClick={() => completeLessonMutation.mutate(lesson.id)}
                    disabled={lesson.completed || completeLessonMutation.isPending}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-[#22A06B] px-4 py-2 text-xs font-bold text-white disabled:opacity-60"
                  >
                    <CheckCircle2 className="h-4 w-4" />
                    {lesson.completed ? 'Completed' : 'Mark Complete'}
                  </button>
                </div>
                <p className="text-sm leading-relaxed">{lesson.explanation}</p>
                {lesson.objectives.length > 0 && (
                  <div>
                    <h3 className="text-xs font-bold uppercase text-[#6546D8] mb-1">Learning Objectives</h3>
                    <ul className="list-disc pl-5 text-sm space-y-1">
                      {lesson.objectives.map((o, i) => <li key={i}>{o}</li>)}
                    </ul>
                  </div>
                )}
                {lesson.code_example && (
                  <div>
                    <h3 className="text-xs font-bold uppercase text-[#6546D8] mb-1">Example</h3>
                    <pre className="rounded-xl bg-[#17164B] text-[#DCEBFF] p-4 text-xs overflow-x-auto">{lesson.code_example}</pre>
                    {lesson.expected_output && (
                      <p className="mt-1.5 text-xs text-[#74748F]">Expected output: <code>{lesson.expected_output}</code></p>
                    )}
                  </div>
                )}
                {lesson.common_mistakes.length > 0 && (
                  <div className="rounded-xl bg-[#FFF7E9] p-3.5 text-xs text-[#694800]">
                    <strong>Common Mistakes:</strong>
                    <ul className="list-disc pl-4 mt-1 space-y-0.5">
                      {lesson.common_mistakes.map((m, i) => <li key={i}>{m}</li>)}
                    </ul>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      {(tab === 'compiler' || tab === 'arena') && (
        <div className="grid lg:grid-cols-12 gap-6">
          {tab === 'arena' && (
            <div className="lg:col-span-4 space-y-3">
              <div className="ollie-card p-4 space-y-2">
                <h3 className="text-xs font-bold uppercase text-[#74748F]">Problems</h3>
                {problems.map((p) => (
                  <button
                    key={p.id}
                    onClick={() => {
                      setSelectedProblemId(p.id);
                      setOutput(null);
                    }}
                    className={`w-full text-left rounded-xl border p-3 transition ${
                      selectedProblemId === p.id ? 'border-[#6546D8] bg-[#EAE6FF]/60' : 'border-[#e6e4fa] hover:bg-[#F7F8FF] dark:border-[#2b2d63]'
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-bold text-[#17164B] dark:text-white">{p.title}</span>
                      {p.status === 'solved' && <CheckCircle2 className="h-3.5 w-3.5 text-[#22A06B]" />}
                    </div>
                    <p className="text-[11px] text-[#74748F] capitalize mt-0.5">{p.topic} · {p.difficulty}</p>
                  </button>
                ))}
              </div>

              {problem && (
                <div className="ollie-card p-4 space-y-3 text-xs">
                  <h4 className="text-sm font-bold text-[#17164B] dark:text-white">{problem.title}</h4>
                  <p className="leading-relaxed">{problem.description}</p>
                  <p><strong>Input:</strong> {problem.input_format}</p>
                  <p><strong>Output:</strong> {problem.output_format}</p>
                  <p><strong>Constraints:</strong> {problem.constraints}</p>
                  <div className="space-y-1.5">
                    {problem.sample_cases.map((sc, i) => (
                      <div key={i} className="rounded-lg bg-[#F7F8FF] dark:bg-[#111230] p-2">
                        <p><strong>Sample {i + 1} In:</strong> <code>{sc.input.trim()}</code></p>
                        <p><strong>Out:</strong> <code>{sc.expected_output}</code></p>
                      </div>
                    ))}
                    <p className="text-[11px] text-[#74748F]">+ {problem.hidden_test_count} private server-side test cases (hidden from browser)</p>
                  </div>
                </div>
              )}
            </div>
          )}

          <div className={tab === 'arena' ? 'lg:col-span-8 space-y-4' : 'lg:col-span-12 space-y-4'}>
            <div className="ollie-card overflow-hidden">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#e6e4fa] px-4 py-3 dark:border-[#2b2d63]">
                <select
                  value={lang}
                  onChange={(e) => handleLanguageChange(e.target.value)}
                  className="rounded-xl border border-[#d9d4fc] bg-[#F7F8FF] px-3 py-1.5 text-xs font-semibold text-[#17164B] dark:bg-[#111230] dark:text-white"
                >
                  {(langData?.languages || [{ slug: 'python', name: 'Python' }]).map((l) => (
                    <option key={l.slug} value={l.slug}>{l.name}</option>
                  ))}
                </select>

                <div className="flex flex-wrap items-center gap-2">
                  <button
                    onClick={() => {
                      const starter = langData?.languages.find((l) => l.slug === lang)?.starter_code || '';
                      setCode(starter);
                    }}
                    className="inline-flex items-center gap-1 rounded-xl border border-[#e0dcff] px-3 py-1.5 text-xs font-semibold hover:bg-[#EAE6FF]"
                  >
                    <RotateCcw className="h-3.5 w-3.5" /> Reset
                  </button>
                  <button
                    onClick={() => runMutation.mutate()}
                    disabled={runMutation.isPending}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-[#34218A] px-4 py-1.5 text-xs font-bold text-white hover:bg-[#6546D8] disabled:opacity-50"
                  >
                    <Play className="h-3.5 w-3.5" /> {runMutation.isPending ? 'Running...' : 'Run Code'}
                  </button>
                  {tab === 'arena' && selectedProblemId && (
                    <button
                      onClick={() => submitMutation.mutate()}
                      disabled={submitMutation.isPending}
                      className="inline-flex items-center gap-1.5 rounded-xl bg-[#22A06B] px-4 py-1.5 text-xs font-bold text-white hover:opacity-90 disabled:opacity-50"
                    >
                      <Send className="h-3.5 w-3.5" /> {submitMutation.isPending ? 'Judging...' : 'Submit'}
                    </button>
                  )}
                </div>
              </div>

              <CodeMirror
                value={code}
                height="320px"
                extensions={extensions}
                onChange={(val) => setCode(val)}
                theme="dark"
              />

              <div className="grid sm:grid-cols-2 gap-3 p-4 border-t border-[#e6e4fa] dark:border-[#2b2d63]">
                <div>
                  <label className="block text-[11px] font-bold uppercase text-[#74748F] mb-1">Standard Input (stdin)</label>
                  <textarea
                    value={stdin}
                    onChange={(e) => setStdin(e.target.value)}
                    rows={3}
                    placeholder="Optional input..."
                    className="w-full rounded-xl border border-[#d9d4fc] bg-[#F7F8FF] p-2.5 text-xs font-mono outline-none dark:bg-[#111230] dark:border-[#343875]"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-bold uppercase text-[#74748F] mb-1">
                    Output {output?.status ? `· ${output.status}` : ''}
                  </label>
                  <pre className="h-[74px] overflow-auto rounded-xl bg-[#17164B] p-2.5 text-xs text-[#DCEBFF] font-mono">
                    {output ? (output.stdout || '') + (output.stderr ? `\n${output.stderr}` : '') || '(no output)' : 'Click Run Code to execute.'}
                  </pre>
                </div>
              </div>
            </div>

            <div className="ollie-card p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-xs font-bold text-[#17164B] dark:text-white flex items-center gap-1.5">
                  <Sparkles className="h-4 w-4 text-[#6546D8]" /> AI Coding Mentor
                </h3>
                <div className="flex flex-wrap gap-1.5">
                  {(['hint', 'explain', 'debug', 'complexity'] as const).map((mode) => (
                    <button
                      key={mode}
                      onClick={() => mentorMutation.mutate(mode)}
                      disabled={mentorMutation.isPending}
                      className="rounded-lg border border-[#d9d4fc] bg-[#EAE6FF]/60 px-2.5 py-1 text-[11px] font-semibold capitalize text-[#34218A] hover:bg-[#EAE6FF]"
                    >
                      {mode === 'hint' ? 'Hint Only' : mode}
                    </button>
                  ))}
                </div>
              </div>
              {mentorReply && (
                <div className="rounded-xl bg-[#F7F8FF] dark:bg-[#111230] p-3 text-xs leading-relaxed whitespace-pre-wrap">
                  {mentorReply}
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
