import React, { createContext, useContext, useEffect, useState } from 'react';
import type { Session, User } from '@supabase/supabase-js';
import { isSupabaseConfigured, supabase } from '../services/supabase';
import { apiFetch, type StudentProfile } from '../services/api';

interface UserPreferences {
  theme: 'light' | 'dark';
  language: 'en' | 'ta';
  ollie_tour_completed: boolean;
  ollie_tips_enabled: boolean;
  reduced_motion: boolean;
}

interface AuthContextValue {
  session: Session | null;
  user: User | null;
  profile: StudentProfile | null;
  preferences: UserPreferences;
  loading: boolean;
  supabaseReady: boolean;
  theme: 'light' | 'dark';
  language: 'en' | 'ta';
  toggleTheme: () => void;
  setLanguage: (lang: 'en' | 'ta') => void;
  refreshProfile: () => Promise<void>;
  signOut: () => Promise<void>;
  completeTour: () => Promise<void>;
}

const defaultPrefs: UserPreferences = {
  theme: 'light',
  language: 'en',
  ollie_tour_completed: false,
  ollie_tips_enabled: true,
  reduced_motion: false,
};

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [session, setSession] = useState<Session | null>(null);
  const [profile, setProfile] = useState<StudentProfile | null>(null);
  const [preferences, setPreferences] = useState<UserPreferences>(defaultPrefs);
  const [loading, setLoading] = useState(true);
  const [theme, setTheme] = useState<'light' | 'dark'>(() => {
    const saved = localStorage.getItem('studentos_theme');
    return saved === 'dark' ? 'dark' : 'light';
  });
  const [language, setLangState] = useState<'en' | 'ta'>('en');

  useEffect(() => {
    document.documentElement.classList.toggle('dark', theme === 'dark');
    localStorage.setItem('studentos_theme', theme);
  }, [theme]);

  const refreshProfile = async () => {
    if (!supabase) return;
    try {
      const data = await apiFetch<{ profile: StudentProfile; preferences: UserPreferences }>('/auth/profile');
      setProfile(data.profile);
      setPreferences(data.preferences);
      if (data.preferences?.language) setLangState(data.preferences.language);
    } catch {
      // Backend might be offline or DB not yet connected; UI surfaces honest state
      setProfile(null);
    }
  };

  useEffect(() => {
    if (!supabase) {
      setLoading(false);
      return;
    }

    supabase.auth.getSession().then(({ data }) => {
      setSession(data.session);
      setLoading(false);
      if (data.session) {
        refreshProfile();
      }
    });

    const { data: listener } = supabase.auth.onAuthStateChange((_event, nextSession) => {
      setSession(nextSession);
      if (nextSession) {
        refreshProfile();
      } else {
        setProfile(null);
      }
    });

    return () => {
      listener.subscription.unsubscribe();
    };
  }, []);

  const toggleTheme = () => {
    const next = theme === 'light' ? 'dark' : 'light';
    setTheme(next);
    if (session) {
      apiFetch('/preferences', { method: 'PUT', body: JSON.stringify({ theme: next }) }).catch(() => {});
    }
  };

  const setLanguage = (lang: 'en' | 'ta') => {
    setLangState(lang);
    if (session) {
      apiFetch('/preferences', { method: 'PUT', body: JSON.stringify({ language: lang }) }).catch(() => {});
    }
  };

  const completeTour = async () => {
    setPreferences((p) => ({ ...p, ollie_tour_completed: true }));
    localStorage.setItem('ollie_tour_completed', 'true');
    if (session) {
      await apiFetch('/preferences', { method: 'PUT', body: JSON.stringify({ ollie_tour_completed: true }) }).catch(() => {});
    }
  };

  const signOut = async () => {
    if (supabase) await supabase.auth.signOut();
    setSession(null);
    setProfile(null);
  };

  return (
    <AuthContext.Provider
      value={{
        session,
        user: session?.user ?? null,
        profile,
        preferences,
        loading,
        supabaseReady: isSupabaseConfigured,
        theme,
        language,
        toggleTheme,
        setLanguage,
        refreshProfile,
        signOut,
        completeTour,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
