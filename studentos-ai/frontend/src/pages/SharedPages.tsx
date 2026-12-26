import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Bell, Download, ShieldCheck, Trash2 } from 'lucide-react';
import { apiFetch, type HealthResponse } from '../services/api';
import { useAuth } from '../hooks/useAuth';
import { OLLIE_ASSETS } from '../components/ollie/OllieMascot';

export function NotificationsPage() {
  const qc = useQueryClient();
  const { data = [] } = useQuery({
    queryKey: ['notifications'],
    queryFn: () => apiFetch<Array<{ id: string; title: string; message: string; is_read: boolean; created_at: string }>>('/notifications'),
  });

  const markRead = useMutation({
    mutationFn: (id: string) => apiFetch(`/notifications/${id}/read`, { method: 'PATCH' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['notifications'] }),
  });

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-extrabold text-[#17164B] dark:text-white flex items-center gap-2">
        <Bell className="h-5 w-5 text-[#6546D8]" /> Notifications
      </h1>
      {data.length === 0 ? (
        <div className="ollie-card p-6 text-xs text-[#74748F]">No notifications yet.</div>
      ) : (
        data.map((n) => (
          <div key={n.id} className={`ollie-card p-4 flex items-start justify-between gap-4 ${n.is_read ? 'opacity-70' : ''}`}>
            <div>
              <p className="text-sm font-bold text-[#17164B] dark:text-white">{n.title}</p>
              <p className="text-xs text-[#74748F] mt-1">{n.message}</p>
            </div>
            {!n.is_read && (
              <button onClick={() => markRead.mutate(n.id)} className="text-xs font-semibold text-[#34218A] hover:underline shrink-0">
                Mark read
              </button>
            )}
          </div>
        ))
      )}
    </div>
  );
}

export function SettingsPage() {
  const { profile, refreshProfile, signOut } = useAuth();
  const [college, setCollege] = useState(profile?.college || '');
  const [degree, setDegree] = useState(profile?.degree || '');
  const [targetRole, setTargetRole] = useState(profile?.target_role || '');
  const [msg, setMsg] = useState<string | null>(null);

  const saveProfile = useMutation({
    mutationFn: () =>
      apiFetch('/profile', {
        method: 'PUT',
        body: JSON.stringify({ college, degree, target_role: targetRole }),
      }),
    onSuccess: async () => {
      await refreshProfile();
      setMsg('Profile updated!');
    },
  });

  const handleExport = async () => {
    const data = await apiFetch('/account/export');
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'studentos-my-data.json';
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleDelete = async () => {
    if (!window.confirm('Delete all your StudentOS AI application records? This cannot be undone.')) return;
    await apiFetch('/account', { method: 'DELETE' });
    await signOut();
  };

  return (
    <div className="max-w-2xl space-y-6">
      <h1 className="text-xl font-extrabold text-[#17164B] dark:text-white">Profile & Privacy Settings</h1>
      {msg && <p className="text-xs font-semibold text-[#22A06B]">{msg}</p>}

      <div className="ollie-card p-6 space-y-3">
        <input value={college} onChange={(e) => setCollege(e.target.value)} placeholder="College / University" className="w-full rounded-xl border border-[#d9d4fc] px-3 py-2 text-sm dark:bg-[#111230]" />
        <input value={degree} onChange={(e) => setDegree(e.target.value)} placeholder="Degree (e.g., B.E. CSE)" className="w-full rounded-xl border border-[#d9d4fc] px-3 py-2 text-sm dark:bg-[#111230]" />
        <input value={targetRole} onChange={(e) => setTargetRole(e.target.value)} placeholder="Target Role" className="w-full rounded-xl border border-[#d9d4fc] px-3 py-2 text-sm dark:bg-[#111230]" />
        <button onClick={() => saveProfile.mutate()} className="rounded-xl bg-[#34218A] px-5 py-2 text-sm font-bold text-white">
          Save Profile
        </button>
      </div>

      <div className="ollie-card p-6 space-y-3">
        <h2 className="text-sm font-bold text-[#17164B] dark:text-white">Data Rights (DPDP-aligned)</h2>
        <div className="flex flex-wrap gap-3">
          <button onClick={handleExport} className="inline-flex items-center gap-1.5 rounded-xl border border-[#d9d4fc] px-4 py-2 text-xs font-semibold hover:bg-[#EAE6FF]">
            <Download className="h-4 w-4" /> Export My Data (JSON)
          </button>
          <button onClick={handleDelete} className="inline-flex items-center gap-1.5 rounded-xl border border-[#E85D75]/50 px-4 py-2 text-xs font-semibold text-[#a1223a] hover:bg-[#E85D75]/10">
            <Trash2 className="h-4 w-4" /> Delete My App Data
          </button>
        </div>
      </div>
    </div>
  );
}

export function HelpPage() {
  const { data: health } = useQuery({
    queryKey: ['health'],
    queryFn: () => apiFetch<HealthResponse>('/health', { skipAuth: true }),
  });

  return (
    <div className="grid md:grid-cols-2 gap-6">
      <div className="ollie-card p-6 space-y-3">
        <h1 className="text-xl font-extrabold text-[#17164B] dark:text-white">Meet Ollie & System Status</h1>
        <p className="text-xs text-[#74748F] leading-relaxed">
          Live status from <code>/api/v1/health</code> showing which external services are currently connected.
        </p>
        <ul className="text-xs space-y-2 pt-2">
          <li>Database Connected: <strong>{health?.database.connected ? `Yes (${health.database.dialect})` : 'No'}</strong></li>
          <li>Supabase Auth Configured: <strong>{health?.integrations.supabase_auth.configured ? 'Yes' : 'Pending keys'}</strong></li>
          <li>AI Provider ({health?.integrations.ai.provider || 'none'}): <strong>{health?.integrations.ai.configured ? 'Connected' : 'Pending key'}</strong></li>
          <li>Compiler ({health?.integrations.compiler.provider || 'none'}): <strong>{health?.integrations.compiler.configured ? 'Connected' : 'Pending key'}</strong></li>
        </ul>
      </div>
      <div className="ollie-card p-4">
        <img src={OLLIE_ASSETS.poster} alt="Ollie official mascot poster" className="w-full rounded-2xl" />
      </div>
    </div>
  );
}

export function AdminPage() {
  const { data, error } = useQuery({
    queryKey: ['admin-overview'],
    queryFn: () => apiFetch<{ users_count: number; documents_count: number; courses_count: number; problems_count: number; submissions_count: number; internships_count: number }>('/admin/overview'),
  });

  if (error) {
    return <div className="ollie-card p-6 text-sm text-[#a1223a]">Access denied or unavailable: {error instanceof Error ? error.message : 'Forbidden'}</div>;
  }

  return (
    <div className="space-y-5">
      <h1 className="text-xl font-extrabold text-[#17164B] dark:text-white flex items-center gap-2">
        <ShieldCheck className="h-5 w-5 text-[#FFC247]" /> Admin Overview
      </h1>
      <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
        {[
          ['Users', data?.users_count ?? 0],
          ['Documents', data?.documents_count ?? 0],
          ['Courses', data?.courses_count ?? 0],
          ['Problems', data?.problems_count ?? 0],
          ['Submissions', data?.submissions_count ?? 0],
          ['Verified Internships', data?.internships_count ?? 0],
        ].map(([label, val]) => (
          <div key={String(label)} className="ollie-card p-5">
            <p className="text-2xl font-extrabold text-[#17164B] dark:text-white">{val}</p>
            <p className="text-xs text-[#74748F]">{label}</p>
          </div>
        ))}
      </div>
    </div>
  );
}
