import React from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowRight,
  BookOpen,
  Briefcase,
  Code2,
  Compass,
  FolderGit2,
  Globe,
  BarChart3,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import { OLLIE_ASSETS, OllieAvatar } from '../components/ollie/OllieMascot';

const MODULES = [
  { title: 'AI Study Room', desc: 'Private PDF library, PyMuPDF extraction, page-grounded citations & quizzes.', icon: BookOpen },
  { title: 'CodeLab', desc: 'Tutorials in 8 languages, CodeMirror 6 editor, remote compiler & hidden-test judge.', icon: Code2 },
  { title: 'AI Skill Mentor', desc: 'Diagnostic assessments, strength/weakness profile & personalized weekly roadmaps.', icon: Compass },
  { title: 'Project Evaluator', desc: 'Submit projects for architecture, security, viva & interview feedback.', icon: FolderGit2 },
  { title: 'Career Launchpad', desc: 'Aptitude practice, mock interviews, honest resume builder & verified internships.', icon: Briefcase },
  { title: 'Student Portfolio', desc: 'Shareable public profile URL with per-section privacy controls.', icon: Globe },
  { title: 'Growth Analytics', desc: 'Unified streaks, quiz scores, coding accuracy & real database insights.', icon: BarChart3 },
];

export function WelcomePage() {
  return (
    <div className="min-h-screen bg-[#F7F8FF] text-[#202044]">
      <header className="max-w-7xl mx-auto px-4 sm:px-6 h-20 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <OllieAvatar size={42} />
          <span className="text-xl font-extrabold text-[#17164B]">
            StudentOS <span className="text-[#6546D8]">AI</span>
          </span>
        </div>
        <div className="flex items-center gap-3">
          <Link
            to="/plans"
            className="rounded-xl px-4 py-2 text-sm font-semibold text-[#17164B] hover:bg-[#EAE6FF]"
          >
            Pricing
          </Link>
          <Link
            to="/auth"
            className="rounded-xl px-4 py-2 text-sm font-semibold text-[#17164B] hover:bg-[#EAE6FF]"
          >
            Sign In
          </Link>
          <Link
            to="/auth"
            className="rounded-xl bg-[#34218A] px-4 py-2 text-sm font-bold text-white shadow hover:bg-[#6546D8]"
          >
            Get Started Free
          </Link>
        </div>
      </header>

      <main className="max-w-7xl mx-auto px-4 sm:px-6 py-8 sm:py-12">
        <section className="grid lg:grid-cols-12 gap-8 items-center">
          <div className="lg:col-span-6 space-y-5">
            <div className="inline-flex items-center gap-2 rounded-full bg-[#EAE6FF] px-3.5 py-1.5 text-xs font-bold text-[#34218A]">
              <Sparkles className="h-3.5 w-3.5 text-[#6546D8]" /> Meet Ollie — Your Wise Owl Study Buddy
            </div>
            <h1 className="text-4xl sm:text-5xl font-extrabold tracking-tight text-[#17164B] leading-[1.12]">
              One Unified OS for Every Engineering Student.
            </h1>
            <p className="text-base sm:text-lg text-[#74748F] leading-relaxed">
              Learn smarter with page-grounded PDFs, practise better with sandboxed coding & aptitude,
              evaluate real projects, and launch your career — all powered by one account and database.
            </p>
            <div className="flex flex-wrap gap-3 pt-2">
              <Link
                to="/auth"
                className="inline-flex items-center gap-2 rounded-xl bg-[#34218A] px-6 py-3.5 text-sm font-bold text-white shadow-lg hover:bg-[#6546D8] transition"
              >
                Start Learning Free <ArrowRight className="h-4 w-4" />
              </Link>
              <a
                href="#modules"
                className="inline-flex items-center gap-2 rounded-xl border border-[#d9d4fc] bg-white px-6 py-3.5 text-sm font-semibold text-[#17164B] hover:bg-[#EAE6FF]"
              >
                Explore 7 Modules
              </a>
            </div>
            <div className="flex items-center gap-2 text-xs text-[#74748F] pt-2">
              <ShieldCheck className="h-4 w-4 text-[#22A06B]" />
              <span>Supabase Auth · PostgreSQL RLS · Zero fabricated data · Free-tier ready</span>
            </div>
          </div>

          <div className="lg:col-span-6">
            <img
              src={OLLIE_ASSETS.poster}
              alt="Ollie — Your StudentOS AI Study Buddy"
              className="w-full rounded-3xl shadow-2xl border-4 border-white"
            />
          </div>
        </section>

        <section id="modules" className="mt-20">
          <div className="text-center max-w-2xl mx-auto mb-10">
            <h2 className="text-3xl font-extrabold text-[#17164B]">Seven Connected Modules. One Student Profile.</h2>
            <p className="text-sm text-[#74748F] mt-2">
              No disconnected apps. Every lesson, quiz, coding verdict, project review, and resume feeds your growth dashboard.
            </p>
          </div>
          <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-5">
            {MODULES.map(({ title, desc, icon: Icon }) => (
              <div key={title} className="ollie-card p-6 hover:border-[#6546D8]/40 transition">
                <div className="h-10 w-10 rounded-xl bg-[#EAE6FF] text-[#34218A] flex items-center justify-center mb-4">
                  <Icon className="h-5 w-5" />
                </div>
                <h3 className="text-base font-bold text-[#17164B]">{title}</h3>
                <p className="text-sm text-[#74748F] mt-1.5 leading-relaxed">{desc}</p>
              </div>
            ))}
          </div>
        </section>
      </main>
    </div>
  );
}
