import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertCircle, BookOpen, CheckCircle2, FileText, Loader2, Send, Sparkles, Trash2, Upload } from 'lucide-react';
import { apiFetch } from '../../services/api';
import { useAuth } from '../../hooks/useAuth';
import { OllieCompanion } from '../../components/ollie/OllieMascot';

interface StudyDoc {
  id: string;
  title: string;
  original_filename: string;
  page_count: number;
  status: string;
  is_scanned_warning: boolean;
  error_message?: string | null;
  created_at?: string;
}

interface Citation {
  page: number;
  score: number;
  excerpt: string;
}

interface ChatMsg {
  role: 'user' | 'assistant';
  content: string;
  citations?: Citation[];
}

interface QuizPayload {
  id: string;
  title: string;
  questions: Array<{
    id: string;
    prompt: string;
    source_page?: number;
    options: Array<{ id: string; label: string; text: string }>;
  }>;
}

export function StudyRoomPage() {
  const qc = useQueryClient();
  const { language } = useAuth();
  const [selectedDocId, setSelectedDocId] = useState<string | null>(null);
  const [question, setQuestion] = useState('');
  const [messages, setMessages] = useState<ChatMsg[]>([]);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [quizCount, setQuizCount] = useState(5);
  const [quizDiff, setQuizDiff] = useState<'easy' | 'medium' | 'hard'>('medium');
  const [activeQuiz, setActiveQuiz] = useState<QuizPayload | null>(null);
  const [quizAnswers, setQuizAnswers] = useState<Record<string, string>>({});
  const [quizResult, setQuizResult] = useState<{ score: number; total_questions: number; percentage: number } | null>(null);

  const { data: docs = [], isLoading } = useQuery({
    queryKey: ['documents'],
    queryFn: () => apiFetch<StudyDoc[]>('/documents'),
    refetchInterval: (query) => {
      const list = query.state.data || [];
      return list.some((d) => d.status === 'uploaded' || d.status === 'processing') ? 3000 : false;
    },
  });

  const activeDoc = docs.find((d) => d.id === selectedDocId) || docs[0] || null;

  const uploadMutation = useMutation({
    mutationFn: async (file: File) => {
      const fd = new FormData();
      fd.append('file', file);
      return apiFetch<StudyDoc>('/documents/upload', { method: 'POST', body: fd });
    },
    onSuccess: (doc) => {
      qc.invalidateQueries({ queryKey: ['documents'] });
      setSelectedDocId(doc.id);
      setFeedback(`Uploaded "${doc.title}". PyMuPDF extraction started.`);
    },
    onError: (err) => setFeedback(err instanceof Error ? err.message : 'Upload failed'),
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => apiFetch(`/documents/${id}`, { method: 'DELETE' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['documents'] });
      setSelectedDocId(null);
      setMessages([]);
    },
  });

  const chatMutation = useMutation({
    mutationFn: (q: string) =>
      apiFetch<{ answer: string; citations: Citation[]; ai_configured: boolean }>('/chat', {
        method: 'POST',
        body: JSON.stringify({ document_id: activeDoc!.id, question: q, language }),
      }),
    onSuccess: (res) => {
      setMessages((prev) => [...prev, { role: 'assistant', content: res.answer, citations: res.citations }]);
    },
    onError: (err) => {
      setMessages((prev) => [
        ...prev,
        { role: 'assistant', content: err instanceof Error ? err.message : 'Query failed.' },
      ]);
    },
  });

  const quizGenMutation = useMutation({
    mutationFn: () =>
      apiFetch<QuizPayload>('/quizzes/generate', {
        method: 'POST',
        body: JSON.stringify({
          document_id: activeDoc!.id,
          question_count: quizCount,
          difficulty: quizDiff,
          language,
        }),
      }),
    onSuccess: (quiz) => {
      setActiveQuiz(quiz);
      setQuizAnswers({});
      setQuizResult(null);
      setFeedback(null);
    },
    onError: (err) => setFeedback(err instanceof Error ? err.message : 'Quiz generation unavailable'),
  });

  const quizSubmitMutation = useMutation({
    mutationFn: () =>
      apiFetch<{ score: number; total_questions: number; percentage: number }>(`/quizzes/${activeQuiz!.id}/submit`, {
        method: 'POST',
        body: JSON.stringify({
          answers: Object.entries(quizAnswers).map(([question_id, selected_option_id]) => ({
            question_id,
            selected_option_id,
          })),
        }),
      }),
    onSuccess: (res) => {
      setQuizResult(res);
      qc.invalidateQueries({ queryKey: ['dashboard'] });
    },
  });

  const handleAsk = (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeDoc || !question.trim()) return;
    const q = question.trim();
    setMessages((prev) => [...prev, { role: 'user', content: q }]);
    setQuestion('');
    chatMutation.mutate(q);
  };

  return (
    <div className="space-y-6">
      <OllieCompanion
        compact
        message="Let's learn this topic together! Upload a PDF to your private library, ask questions, and check exact page citations."
      />

      {feedback && (
        <div className="rounded-xl border border-[#d9d4fc] bg-[#EAE6FF]/60 px-4 py-2.5 text-xs text-[#17164B] flex items-center justify-between">
          <span>{feedback}</span>
          <button onClick={() => setFeedback(null)} className="font-bold">×</button>
        </div>
      )}

      <div className="grid lg:grid-cols-12 gap-6">
        {/* PDF Library */}
        <div className="lg:col-span-4 ollie-card p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-bold text-[#17164B] dark:text-white flex items-center gap-2">
              <BookOpen className="h-4 w-4 text-[#6546D8]" /> My PDF Library
            </h2>
            <label className="cursor-pointer inline-flex items-center gap-1.5 rounded-xl bg-[#34218A] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#6546D8]">
              <Upload className="h-3.5 w-3.5" />
              {uploadMutation.isPending ? 'Uploading...' : 'Upload PDF'}
              <input
                type="file"
                accept="application/pdf,.pdf"
                className="hidden"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) uploadMutation.mutate(f);
                  e.target.value = '';
                }}
              />
            </label>
          </div>

          {isLoading ? (
            <p className="text-xs text-[#74748F]">Loading documents...</p>
          ) : docs.length === 0 ? (
            <div className="rounded-xl border border-dashed border-[#c9c3f5] p-6 text-center text-xs text-[#74748F]">
              <FileText className="h-8 w-8 mx-auto mb-2 text-[#6546D8]/50" />
              No PDFs yet. Upload lecture notes or textbook chapters (private storage, max 20 MB).
            </div>
          ) : (
            <ul className="space-y-2">
              {docs.map((d) => (
                <li
                  key={d.id}
                  onClick={() => {
                    setSelectedDocId(d.id);
                    setMessages([]);
                    setActiveQuiz(null);
                  }}
                  className={`cursor-pointer rounded-xl border p-3 transition ${
                    activeDoc?.id === d.id
                      ? 'border-[#6546D8] bg-[#EAE6FF]/60 dark:bg-[#25285a]'
                      : 'border-[#e6e4fa] hover:bg-[#F7F8FF] dark:border-[#2b2d63]'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="text-xs font-bold text-[#17164B] dark:text-white truncate">{d.title}</p>
                      <p className="text-[11px] text-[#74748F] mt-0.5">
                        {d.page_count} page{d.page_count === 1 ? '' : 's'} ·{' '}
                        <span className="capitalize font-medium">{d.status}</span>
                      </p>
                    </div>
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        deleteMutation.mutate(d.id);
                      }}
                      title="Delete PDF"
                      className="text-[#74748F] hover:text-[#E85D75] p-1"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                  {d.is_scanned_warning && (
                    <p className="mt-1.5 text-[11px] text-[#9e6900] flex items-center gap-1">
                      <AlertCircle className="h-3 w-3" /> Scanned PDF detected (OCR planned)
                    </p>
                  )}
                </li>
              ))}
            </ul>
          )}
        </div>

        {/* RAG Chat & Quiz Generator */}
        <div className="lg:col-span-8 space-y-5">
          <div className="ollie-card flex flex-col min-h-[420px]">
            <div className="border-b border-[#e6e4fa] px-5 py-3.5 flex flex-wrap items-center justify-between gap-2 dark:border-[#2b2d63]">
              <div>
                <h2 className="text-sm font-bold text-[#17164B] dark:text-white">
                  {activeDoc ? activeDoc.title : 'Select or upload a PDF to begin'}
                </h2>
                <p className="text-[11px] text-[#74748F]">Answers strictly cite pages extracted from your PDF</p>
              </div>
              {activeDoc?.status === 'completed' && (
                <div className="flex items-center gap-2">
                  <select
                    value={quizCount}
                    onChange={(e) => setQuizCount(Number(e.target.value))}
                    className="rounded-lg border border-[#d9d4fc] px-2 py-1 text-xs bg-white dark:bg-[#111230]"
                  >
                    {[5, 10, 15, 20].map((n) => (
                      <option key={n} value={n}>{n} Qs</option>
                    ))}
                  </select>
                  <select
                    value={quizDiff}
                    onChange={(e) => setQuizDiff(e.target.value as 'easy' | 'medium' | 'hard')}
                    className="rounded-lg border border-[#d9d4fc] px-2 py-1 text-xs bg-white dark:bg-[#111230]"
                  >
                    <option value="easy">Easy</option>
                    <option value="medium">Medium</option>
                    <option value="hard">Hard</option>
                  </select>
                  <button
                    onClick={() => quizGenMutation.mutate()}
                    disabled={quizGenMutation.isPending}
                    className="inline-flex items-center gap-1 rounded-xl bg-[#FFC247] px-3 py-1.5 text-xs font-bold text-[#17164B] hover:opacity-90 disabled:opacity-50"
                  >
                    <Sparkles className="h-3.5 w-3.5" />
                    {quizGenMutation.isPending ? 'Generating...' : 'Generate Quiz'}
                  </button>
                </div>
              )}
            </div>

            <div className="flex-1 overflow-y-auto p-5 space-y-4">
              {messages.length === 0 ? (
                <p className="text-xs text-[#74748F]">
                  Ask a question about the selected PDF. Even without an LLM key configured, StudentOS AI performs real keyword retrieval and shows exact matching page excerpts.
                </p>
              ) : (
                messages.map((m, i) => (
                  <div key={i} className={`flex flex-col ${m.role === 'user' ? 'items-end' : 'items-start'}`}>
                    <div
                      className={`max-w-[88%] rounded-2xl px-4 py-2.5 text-sm leading-relaxed ${
                        m.role === 'user'
                          ? 'bg-[#34218A] text-white'
                          : 'bg-[#F7F8FF] border border-[#e6e4fa] text-[#202044] dark:bg-[#232556] dark:text-[#eef0ff] dark:border-[#343875]'
                      }`}
                    >
                      {m.content}
                    </div>
                    {m.citations && m.citations.length > 0 && (
                      <div className="mt-2 max-w-[88%] space-y-1.5">
                        {m.citations.map((c, ci) => (
                          <div key={ci} className="rounded-xl bg-[#DCEBFF]/60 px-3 py-2 text-[11px] text-[#17164B] dark:bg-[#1f2c5c] dark:text-[#DCEBFF]">
                            <span className="font-bold">Page {c.page}</span> · relevance {c.score} — "{c.excerpt}"
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                ))
              )}
              {chatMutation.isPending && (
                <div className="flex items-center gap-2 text-xs text-[#74748F]">
                  <Loader2 className="h-3.5 w-3.5 animate-spin" /> Searching PDF pages...
                </div>
              )}
            </div>

            <form onSubmit={handleAsk} className="border-t border-[#e6e4fa] p-3 flex gap-2 dark:border-[#2b2d63]">
              <input
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                disabled={!activeDoc || activeDoc.status !== 'completed'}
                placeholder={activeDoc?.status === 'completed' ? 'Ask a question about this PDF...' : 'Upload and wait for a PDF to finish processing'}
                className="flex-1 rounded-xl border border-[#d9d4fc] bg-[#F7F8FF] px-3.5 py-2.5 text-sm outline-none focus:border-[#6546D8] disabled:opacity-50 dark:bg-[#111230] dark:border-[#343875]"
              />
              <button
                type="submit"
                disabled={!activeDoc || activeDoc.status !== 'completed' || !question.trim() || chatMutation.isPending}
                className="inline-flex items-center gap-1.5 rounded-xl bg-[#34218A] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[#6546D8] disabled:opacity-50"
              >
                <Send className="h-4 w-4" /> Ask
              </button>
            </form>
          </div>

          {activeQuiz && (
            <div className="ollie-card p-5 space-y-4">
              <div className="flex items-center justify-between">
                <h3 className="text-base font-bold text-[#17164B] dark:text-white">{activeQuiz.title}</h3>
                {quizResult && (
                  <span className="inline-flex items-center gap-1 rounded-full bg-[#22A06B]/15 px-3 py-1 text-xs font-bold text-[#156945]">
                    <CheckCircle2 className="h-3.5 w-3.5" /> Score: {quizResult.score}/{quizResult.total_questions} ({quizResult.percentage}%)
                  </span>
                )}
              </div>
              {activeQuiz.questions.map((q, idx) => (
                <div key={q.id} className="space-y-2 border-t border-[#f0eeff] pt-3 dark:border-[#2b2d63]">
                  <p className="text-sm font-semibold">
                    {idx + 1}. {q.prompt}
                    {q.source_page && <span className="ml-2 text-[11px] text-[#74748F]">(p. {q.source_page})</span>}
                  </p>
                  <div className="grid sm:grid-cols-2 gap-2">
                    {q.options.map((o) => (
                      <button
                        key={o.id}
                        type="button"
                        onClick={() => setQuizAnswers((p) => ({ ...p, [q.id]: o.id }))}
                        className={`text-left rounded-xl border px-3 py-2 text-xs transition ${
                          quizAnswers[q.id] === o.id
                            ? 'border-[#6546D8] bg-[#EAE6FF] font-semibold text-[#17164B]'
                            : 'border-[#e6e4fa] hover:bg-[#F7F8FF] dark:border-[#2b2d63]'
                        }`}
                      >
                        <span className="font-bold mr-1.5">{o.label}.</span> {o.text}
                      </button>
                    ))}
                  </div>
                </div>
              ))}
              {!quizResult && (
                <button
                  onClick={() => quizSubmitMutation.mutate()}
                  disabled={quizSubmitMutation.isPending}
                  className="rounded-xl bg-[#22A06B] px-5 py-2.5 text-sm font-bold text-white hover:opacity-90"
                >
                  Submit Quiz
                </button>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
