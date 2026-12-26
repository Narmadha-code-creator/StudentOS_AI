import { supabase } from './supabase';

export const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api/v1').replace(/\/$/, '');

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function getAccessToken(): Promise<string | null> {
  if (!supabase) return null;
  const { data } = await supabase.auth.getSession();
  return data.session?.access_token ?? null;
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit & { skipAuth?: boolean } = {}
): Promise<T> {
  const { skipAuth, headers, body, ...rest } = options;
  const finalHeaders = new Headers(headers);

  if (!(body instanceof FormData) && body !== undefined && !finalHeaders.has('Content-Type')) {
    finalHeaders.set('Content-Type', 'application/json');
  }

  if (!skipAuth) {
    const token = await getAccessToken();
    if (token) {
      finalHeaders.set('Authorization', `Bearer ${token}`);
    }
  }

  const res = await fetch(`${API_BASE_URL}${path}`, {
    ...rest,
    headers: finalHeaders,
    body,
  });

  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const err = await res.json();
      msg = err.detail || err.message || msg;
    } catch {
      // keep default status message
    }
    throw new ApiError(res.status, msg);
  }

  if (res.status === 204) {
    return undefined as T;
  }
  return res.json() as Promise<T>;
}

export interface StudentProfile {
  id: string;
  user_id: string;
  email: string;
  full_name: string;
  college?: string | null;
  degree?: string | null;
  department?: string | null;
  graduation_year?: number | null;
  bio?: string | null;
  github_url?: string | null;
  linkedin_url?: string | null;
  preferred_language: 'en' | 'ta';
  target_role?: string | null;
  role: 'student' | 'mentor' | 'admin';
}

export interface HealthResponse {
  status: string;
  service: string;
  environment: string;
  database: { connected: boolean; dialect?: string | null; pgvector_enabled?: boolean | null; reason?: string };
  integrations: {
    supabase_auth: { configured: boolean; jwks_url_set: boolean };
    storage: { backend: string; configured: boolean };
    ai: { provider: string; configured: boolean; embedding_configured: boolean };
    compiler: { provider: string; configured: boolean; supported_languages: string[]; note?: string };
  };
}
