import React, { useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { MessageCircle, Send, Sparkles, X, ChevronLeft, ChevronRight } from 'lucide-react';
import { apiFetch } from '../../services/api';
import { useAuth } from '../../hooks/useAuth';

export const OLLIE_ASSETS = {
  poster: '/mascot/ollie-original-poster.webp',
  character: '/mascot/ollie-character.webp',
  avatar: '/mascot/ollie-avatar.webp',
  upper: '/mascot/ollie-upper.webp',
} as const;

export type OlliePose =
  | 'happy'
  | 'teaching'
  | 'thinking'
  | 'reading'
  | 'coding'
  | 'celebrating'
  | 'encouraging'
  | 'confused'
  | 'idle'
  | 'loading';

const CONTEXT_GREETINGS: Record<string, { tip: string; ctaLabel: string; ctaTo: string }> = {
  '/dashboard': {
    tip: 'Hey there! Ready to make progress today?',
    ctaLabel: 'Open Study Room',
    ctaTo: '/study-room',
  },
  '/study-room': {
    tip: "Let's learn this topic together! Upload a PDF to get page-grounded citations.",
    ctaLabel: 'Go to CodeLab',
    ctaTo: '/codelab',
  },
  '/codelab': {
    tip: "Let's code, practise, and debug together!",
    ctaLabel: 'Check Skill Mentor',
    ctaTo: '/skill-mentor',
  },
  '/skill-mentor': {
    tip: "Let's discover your strengths and build a focused weekly roadmap!",
    ctaLabel: 'Evaluate a Project',
    ctaTo: '/project-evaluator',
  },
  '/project-evaluator': {
    tip: "Show me what you've built! I'll help prepare viva & architecture feedback.",
    ctaLabel: 'Visit Career Launchpad',
    ctaTo: '/career-launchpad',
  },
  '/career-launchpad': {
    tip: "Let's prepare for your future with aptitude tests, mock interviews & resumes!",
    ctaLabel: 'Publish Portfolio',
    ctaTo: '/portfolio',
  },
  '/portfolio': {
    tip: "Let's showcase your talent with a clean, shareable student portfolio!",
    ctaLabel: 'View Analytics',
    ctaTo: '/analytics',
  },
  '/analytics': {
    tip: 'Every real lesson, quiz, and problem adds up here!',
    ctaLabel: 'Back to Dashboard',
    ctaTo: '/dashboard',
  },
};

export function OllieAvatar({
  size = 44,
  pose = 'happy',
  className = '',
  alt = 'Ollie the Wise Owl — StudentOS AI Study Buddy',
}: {
  size?: number;
  pose?: OlliePose;
  className?: string;
  alt?: string;
}) {
  return (
    <div
      className={`relative inline-flex shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-[#DCEBFF] to-[#EAE6FF] ring-2 ring-[#FFC247]/60 overflow-hidden ${
        pose === 'loading' ? 'animate-pulse' : ''
      } ${className}`}
      style={{ width: size, height: size }}
    >
      <img
        src={OLLIE_ASSETS.avatar}
        alt={alt}
        width={size}
        height={size}
        className="h-full w-full object-contain scale-105"
        draggable={false}
      />
    </div>
  );
}

export function OllieSpeechBubble({
  message,
  children,
  className = '',
}: {
  message: string;
  children?: React.ReactNode;
  className?: string;
}) {
  return (
    <div
      className={`relative rounded-2xl border border-[#e0dcff] bg-white px-4 py-3 text-sm text-[#202044] shadow-sm dark:border-[#2e3168] dark:bg-[#1e204b] dark:text-[#eef0ff] ${className}`}
    >
      <p className="font-medium leading-relaxed">{message}</p>
      {children}
    </div>
  );
}

export function OllieCompanion({
  message,
  pose = 'happy',
  action,
  compact = false,
}: {
  message: string;
  pose?: OlliePose;
  action?: { label: string; to: string };
  compact?: boolean;
}) {
  return (
    <div className="flex flex-col sm:flex-row items-center gap-4 rounded-2xl border border-[#e6e4fa] bg-gradient-to-r from-[#EAE6FF]/80 via-[#DCEBFF]/70 to-[#FFF7E9]/80 p-4 dark:border-[#2e3168] dark:from-[#211c54] dark:via-[#19204c] dark:to-[#221d46]">
      <img
        src={OLLIE_ASSETS.character}
        alt="Ollie the Wise Owl"
        className={`${compact ? 'w-20 h-24' : 'w-28 h-32'} object-contain drop-shadow-md ollie-float shrink-0`}
        draggable={false}
      />
      <div className="flex-1 text-center sm:text-left">
        <div className="inline-flex items-center gap-1.5 rounded-full bg-[#FFC247]/25 px-2.5 py-0.5 text-xs font-semibold text-[#17164B] dark:text-[#FFC247] mb-1.5">
          <Sparkles className="h-3 w-3" /> Ollie · Study Buddy
        </div>
        <p className="text-sm sm:text-base font-medium text-[#17164B] dark:text-white leading-relaxed">
          {message}
        </p>
        {action && (
          <Link
            to={action.to}
            className="mt-2.5 inline-flex items-center gap-1 text-xs font-semibold text-[#34218A] hover:text-[#6546D8] dark:text-[#25D8F2]"
          >
            {action.label} →
          </Link>
        )}
      </div>
      <span className="sr-only">Pose: {pose}</span>
    </div>
  );
}

export function OllieAssistantPanel() {
  const location = useLocation();
  const { language } = useAuth();
  const [open, setOpen] = useState(false);
  const [input, setInput] = useState('');
  const [busy, setBusy] = useState(false);
  const [messages, setMessages] = useState<Array<{ role: 'ollie' | 'user'; text: string }>>([]);

  const ctx = CONTEXT_GREETINGS[location.pathname] ?? CONTEXT_GREETINGS['/dashboard'];

  const handleSend = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = input.trim();
    if (!trimmed || busy) return;
    setMessages((prev) => [...prev, { role: 'user', text: trimmed }]);
    setInput('');
    setBusy(true);
    try {
      const res = await apiFetch<{ configured: boolean; reply: string | null; message?: string }>('/ollie/chat', {
        method: 'POST',
        body: JSON.stringify({
          message: trimmed,
          context_module: location.pathname.replace('/', '') || 'dashboard',
          language,
        }),
      });
      setMessages((prev) => [
        ...prev,
        {
          role: 'ollie',
          text: res.configured && res.reply ? res.reply : res.message || 'AI chat is not configured yet.',
        },
      ]);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          role: 'ollie',
          text: err instanceof Error ? err.message : 'Unable to reach StudentOS AI backend right now.',
        },
      ]);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed bottom-20 right-4 z-40 md:bottom-6 md:right-6 no-print">
      {open && (
        <div
          role="dialog"
          aria-label="Ollie AI Study Buddy"
          className="mb-3 flex w-[calc(100vw-2rem)] max-w-sm flex-col overflow-hidden rounded-2xl border border-[#d9d4fc] bg-white shadow-2xl dark:border-[#343875] dark:bg-[#17183c]"
        >
          <div className="flex items-center justify-between bg-gradient-to-r from-[#17164B] via-[#34218A] to-[#6546D8] px-4 py-3 text-white">
            <div className="flex items-center gap-2.5">
              <OllieAvatar size={36} pose={busy ? 'loading' : 'happy'} />
              <div>
                <p className="text-sm font-bold leading-tight">Ollie</p>
                <p className="text-[11px] text-[#DCEBFF]">Your StudentOS AI Study Buddy</p>
              </div>
            </div>
            <button
              onClick={() => setOpen(false)}
              aria-label="Close Ollie panel"
              className="rounded-lg p-1 hover:bg-white/15"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          <div className="max-h-72 space-y-3 overflow-y-auto p-3.5 text-sm">
            <OllieSpeechBubble message={ctx.tip}>
              <Link
                to={ctx.ctaTo}
                onClick={() => setOpen(false)}
                className="mt-2 inline-block text-xs font-semibold text-[#6546D8] hover:underline dark:text-[#25D8F2]"
              >
                {ctx.ctaLabel} →
              </Link>
            </OllieSpeechBubble>

            {messages.map((m, i) => (
              <div key={i} className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                <div
                  className={`max-w-[85%] rounded-2xl px-3.5 py-2 text-xs leading-relaxed ${
                    m.role === 'user'
                      ? 'bg-[#34218A] text-white'
                      : 'bg-[#EAE6FF] text-[#17164B] dark:bg-[#25285a] dark:text-[#eef0ff]'
                  }`}
                >
                  {m.text}
                </div>
              </div>
            ))}
            {busy && <p className="text-xs text-[#74748F]">Ollie is thinking...</p>}
          </div>

          <form onSubmit={handleSend} className="flex items-center gap-2 border-t border-[#e6e4fa] p-2.5 dark:border-[#2e3168]">
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask Ollie about this module..."
              aria-label="Message Ollie"
              className="flex-1 rounded-xl border border-[#e0dcff] bg-[#F7F8FF] px-3 py-2 text-xs outline-none focus:border-[#6546D8] dark:border-[#343875] dark:bg-[#111230] dark:text-white"
            />
            <button
              type="submit"
              disabled={busy || !input.trim()}
              aria-label="Send message to Ollie"
              className="inline-flex h-8 w-8 items-center justify-center rounded-xl bg-[#34218A] text-white hover:bg-[#6546D8] disabled:opacity-50"
            >
              <Send className="h-3.5 w-3.5" />
            </button>
          </form>
        </div>
      )}

      <button
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        aria-label="Toggle Ollie AI Study Buddy"
        className="group flex items-center gap-2 rounded-full bg-[#17164B] py-1.5 pl-1.5 pr-4 text-white shadow-xl ring-2 ring-[#FFC247]/80 transition hover:bg-[#34218A]"
      >
        <OllieAvatar size={40} />
        <span className="text-xs font-semibold hidden sm:inline">Ask Ollie</span>
        <MessageCircle className="h-4 w-4 text-[#25D8F2] sm:hidden" />
      </button>
    </div>
  );
}

const TOUR_STEPS = [
  {
    title: 'Welcome to StudentOS AI!',
    text: "I'm Ollie, your Wise Owl study buddy. Everything—your notes, code, skills, projects, resume, and portfolio—lives under one unified profile.",
  },
  {
    title: 'AI Study Room',
    text: 'Upload lecture PDFs into private storage, ask questions with real page-grounded citations, and generate MCQs when AI is configured.',
  },
  {
    title: 'CodeLab & Practice Arena',
    text: 'Follow structured tutorials, run code inside a sandboxed remote compiler, and solve problems with hidden server-side test cases.',
  },
  {
    title: 'Career Launchpad & Portfolio',
    text: 'Assess your skills, follow weekly roadmaps, evaluate projects, build honest resumes, and publish your shareable student portfolio.',
  },
];

export function OllieGuidedTour({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [step, setStep] = useState(0);
  if (!open) return null;
  const current = TOUR_STEPS[step];

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#17164B]/60 p-4 backdrop-blur-sm">
      <div className="w-full max-w-md rounded-3xl border border-[#e6e4fa] bg-white p-6 shadow-2xl dark:border-[#343875] dark:bg-[#17183c]">
        <div className="flex items-start justify-between">
          <div className="flex items-center gap-3">
            <img src={OLLIE_ASSETS.character} alt="Ollie" className="h-20 w-16 object-contain" />
            <div>
              <span className="text-[11px] font-bold uppercase tracking-wider text-[#6546D8] dark:text-[#25D8F2]">
                Step {step + 1} of {TOUR_STEPS.length}
              </span>
              <h3 className="text-lg font-extrabold text-[#17164B] dark:text-white">{current.title}</h3>
            </div>
          </div>
          <button onClick={onClose} className="text-xs font-medium text-[#74748F] hover:text-[#17164B]">
            Skip
          </button>
        </div>

        <p className="mt-4 text-sm leading-relaxed text-[#202044] dark:text-[#d8dcf8]">{current.text}</p>

        <div className="mt-6 flex items-center justify-between">
          <button
            onClick={() => setStep((s) => Math.max(0, s - 1))}
            disabled={step === 0}
            className="inline-flex items-center gap-1 rounded-xl border border-[#e0dcff] px-3 py-2 text-xs font-semibold text-[#17164B] disabled:opacity-40 dark:border-[#343875] dark:text-white"
          >
            <ChevronLeft className="h-3.5 w-3.5" /> Back
          </button>

          {step < TOUR_STEPS.length - 1 ? (
            <button
              onClick={() => setStep((s) => s + 1)}
              className="inline-flex items-center gap-1 rounded-xl bg-[#34218A] px-4 py-2 text-xs font-semibold text-white hover:bg-[#6546D8]"
            >
              Next <ChevronRight className="h-3.5 w-3.5" />
            </button>
          ) : (
            <button
              onClick={onClose}
              className="rounded-xl bg-[#22A06B] px-4 py-2 text-xs font-semibold text-white hover:opacity-90"
            >
              Finish Tour
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
