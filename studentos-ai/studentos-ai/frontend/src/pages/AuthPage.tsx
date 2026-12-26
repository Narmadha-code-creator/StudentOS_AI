import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { AlertCircle, ArrowRight, CheckCircle2, Lock, Mail, User } from 'lucide-react';
import { supabase, isSupabaseConfigured } from '../services/supabase';
import { OLLIE_ASSETS } from '../components/ollie/OllieMascot';

type AuthMode = 'login' | 'register' | 'forgot';

export function AuthPage() {
  const navigate = useNavigate();
  const [mode, setMode] = useState<AuthMode>('login');
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setInfo(null);

    if (!supabase || !isSupabaseConfigured) {
      setError(
        'Supabase Auth is not configured yet. Add VITE_SUPABASE_URL and VITE_SUPABASE_PUBLISHABLE_KEY to frontend/.env and restart the dev server.'
      );
      return;
    }

    setLoading(true);
    try {
      if (mode === 'register') {
        const { data, error: err } = await supabase.auth.signUp({
          email: email.trim(),
          password,
          options: { data: { full_name: fullName.trim() } },
        });
        if (err) throw err;
        if (data.session) {
          navigate('/dashboard');
        } else {
          setInfo('Account created! Please check your email inbox to verify your address before signing in.');
          setMode('login');
        }
      } else if (mode === 'login') {
        const { error: err } = await supabase.auth.signInWithPassword({
          email: email.trim(),
          password,
        });
        if (err) throw err;
        navigate('/dashboard');
      } else {
        const { error: err } = await supabase.auth.resetPasswordForEmail(email.trim(), {
          redirectTo: `${window.location.origin}/auth`,
        });
        if (err) throw err;
        setInfo('Password reset link sent! Check your email inbox.');
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication error.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-[#DCEBFF] via-[#F7F8FF] to-[#EAE6FF] flex items-center justify-center p-4">
      <div className="w-full max-w-5xl grid md:grid-cols-2 overflow-hidden rounded-3xl border border-[#e6e4fa] bg-white shadow-2xl">
        {/* Canonical Founder-Supplied Ollie Welcome Poster Panel */}
        <div className="relative bg-gradient-to-b from-[#DCEBFF] to-[#EAE6FF] p-6 flex flex-col justify-between">
          <div>
            <Link to="/" className="text-lg font-extrabold text-[#17164B]">
              StudentOS <span className="text-[#6546D8]">AI</span>
            </Link>
            <p className="text-xs text-[#34218A] font-medium mt-0.5">One Account · One Profile · Seven Connected Modules</p>
          </div>
          <img
            src={OLLIE_ASSETS.poster}
            alt="Ollie — Your StudentOS AI Study Buddy"
            className="w-full rounded-2xl shadow-lg my-4 object-cover"
          />
          <p className="text-xs text-[#74748F] text-center">
            Built for engineering & college students · Secured by Supabase Auth & PostgreSQL RLS
          </p>
        </div>

        {/* Auth Form */}
        <div className="p-8 sm:p-10 flex flex-col justify-center">
          <h1 className="text-2xl font-extrabold text-[#17164B]">
            {mode === 'login' && 'Welcome back!'}
            {mode === 'register' && 'Create your StudentOS account'}
            {mode === 'forgot' && 'Reset your password'}
          </h1>
          <p className="text-sm text-[#74748F] mt-1">
            {mode === 'login' && 'Sign in to continue studying, coding, and building with Ollie.'}
            {mode === 'register' && 'Join StudentOS AI with one unified profile across all 7 modules.'}
            {mode === 'forgot' && 'Enter your email to receive a secure password reset link.'}
          </p>

          {!isSupabaseConfigured && (
            <div className="mt-4 flex gap-2.5 rounded-xl border border-[#F4B740]/50 bg-[#FFF7E9] p-3 text-xs text-[#694800]">
              <AlertCircle className="h-4 w-4 shrink-0 text-[#F4B740]" />
              <div>
                <strong>Supabase credentials missing.</strong> Copy <code>frontend/.env.example</code> to{' '}
                <code>frontend/.env</code> and set <code>VITE_SUPABASE_URL</code> and{' '}
                <code>VITE_SUPABASE_PUBLISHABLE_KEY</code>. No fake login is enabled.
              </div>
            </div>
          )}

          {error && (
            <div className="mt-4 flex gap-2 rounded-xl border border-[#E85D75]/40 bg-[#E85D75]/10 p-3 text-xs text-[#a1223a]">
              <AlertCircle className="h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {info && (
            <div className="mt-4 flex gap-2 rounded-xl border border-[#22A06B]/40 bg-[#22A06B]/10 p-3 text-xs text-[#156945]">
              <CheckCircle2 className="h-4 w-4 shrink-0" />
              <span>{info}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="mt-6 space-y-4">
            {mode === 'register' && (
              <div>
                <label className="block text-xs font-semibold text-[#17164B] mb-1.5">Full Name</label>
                <div className="relative">
                  <User className="h-4 w-4 text-[#74748F] absolute left-3 top-3" />
                  <input
                    type="text"
                    required
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="e.g., Priya Sharma"
                    className="w-full rounded-xl border border-[#d9d4fc] bg-[#F7F8FF] pl-10 pr-3 py-2.5 text-sm outline-none focus:border-[#6546D8]"
                  />
                </div>
              </div>
            )}

            <div>
              <label className="block text-xs font-semibold text-[#17164B] mb-1.5">Email Address</label>
              <div className="relative">
                <Mail className="h-4 w-4 text-[#74748F] absolute left-3 top-3" />
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@college.edu"
                  className="w-full rounded-xl border border-[#d9d4fc] bg-[#F7F8FF] pl-10 pr-3 py-2.5 text-sm outline-none focus:border-[#6546D8]"
                />
              </div>
            </div>

            {mode !== 'forgot' && (
              <div>
                <label className="block text-xs font-semibold text-[#17164B] mb-1.5">Password</label>
                <div className="relative">
                  <Lock className="h-4 w-4 text-[#74748F] absolute left-3 top-3" />
                  <input
                    type="password"
                    required
                    minLength={6}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="Minimum 6 characters"
                    className="w-full rounded-xl border border-[#d9d4fc] bg-[#F7F8FF] pl-10 pr-3 py-2.5 text-sm outline-none focus:border-[#6546D8]"
                  />
                </div>
              </div>
            )}

            <button
              type="submit"
              disabled={loading}
              className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-[#34218A] py-3 text-sm font-bold text-white shadow-md hover:bg-[#6546D8] transition disabled:opacity-50"
            >
              {loading ? 'Please wait...' : mode === 'login' ? 'Sign In' : mode === 'register' ? 'Create Account' : 'Send Reset Link'}
              <ArrowRight className="h-4 w-4" />
            </button>
          </form>

          <div className="mt-6 flex flex-wrap items-center justify-between gap-2 text-xs text-[#74748F]">
            {mode === 'login' ? (
              <>
                <button onClick={() => setMode('register')} className="font-semibold text-[#34218A] hover:underline">
                  New here? Create account
                </button>
                <button onClick={() => setMode('forgot')} className="hover:underline">
                  Forgot password?
                </button>
              </>
            ) : (
              <button onClick={() => setMode('login')} className="font-semibold text-[#34218A] hover:underline">
                ← Back to Sign In
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
