import React, { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useParams } from 'react-router-dom';
import { ExternalLink, Globe, Plus } from 'lucide-react';
import { apiFetch } from '../../services/api';
import { OllieCompanion } from '../../components/ollie/OllieMascot';

interface PortfolioData {
  slug: string;
  full_name: string;
  college?: string | null;
  degree?: string | null;
  headline?: string | null;
  about?: string | null;
  github_url?: string | null;
  linkedin_url?: string | null;
  is_public: boolean;
  projects: Array<{ id: string; title: string; description: string; tech_stack: string[]; repo_url?: string | null }>;
  certificates: Array<{ id: string; title: string; issuer: string; issued_date?: string | null }>;
}

export function PortfolioPage() {
  const qc = useQueryClient();
  const { data } = useQuery({
    queryKey: ['my-portfolio'],
    queryFn: () => apiFetch<PortfolioData>('/portfolio'),
  });

  const [headline, setHeadline] = useState('');
  const [about, setAbout] = useState('');
  const [isPublic, setIsPublic] = useState(false);
  const [projTitle, setProjTitle] = useState('');
  const [projDesc, setProjDesc] = useState('');
  const [certTitle, setCertTitle] = useState('');
  const [certIssuer, setCertIssuer] = useState('');
  const [savedMsg, setSavedMsg] = useState<string | null>(null);

  useEffect(() => {
    if (data) {
      setHeadline(data.headline || '');
      setAbout(data.about || '');
      setIsPublic(data.is_public);
    }
  }, [data]);

  const updateMutation = useMutation({
    mutationFn: () =>
      apiFetch<PortfolioData>('/portfolio', {
        method: 'PUT',
        body: JSON.stringify({ headline, about, is_public: isPublic }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['my-portfolio'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      setSavedMsg('Portfolio settings saved!');
    },
  });

  const addProj = useMutation({
    mutationFn: () =>
      apiFetch('/portfolio/projects', {
        method: 'POST',
        body: JSON.stringify({ title: projTitle, description: projDesc }),
      }),
    onSuccess: () => {
      setProjTitle('');
      setProjDesc('');
      qc.invalidateQueries({ queryKey: ['my-portfolio'] });
    },
  });

  const addCert = useMutation({
    mutationFn: () =>
      apiFetch('/portfolio/certificates', {
        method: 'POST',
        body: JSON.stringify({ title: certTitle, issuer: certIssuer }),
      }),
    onSuccess: () => {
      setCertTitle('');
      setCertIssuer('');
      qc.invalidateQueries({ queryKey: ['my-portfolio'] });
    },
  });

  return (
    <div className="space-y-6">
      <OllieCompanion
        compact
        message="Let's showcase your talent! Toggle public visibility whenever you're ready to share your portfolio URL."
      />
      {savedMsg && <div className="rounded-xl bg-[#22A06B]/15 px-4 py-2 text-xs font-semibold text-[#156945]">{savedMsg}</div>}

      <div className="grid lg:grid-cols-2 gap-6">
        <div className="ollie-card p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-bold text-[#17164B] dark:text-white flex items-center gap-2">
              <Globe className="h-4 w-4 text-[#6546D8]" /> Portfolio Settings
            </h2>
            {data?.is_public && (
              <a
                href={`/p/${data.slug}`}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 text-xs font-semibold text-[#34218A] hover:underline dark:text-[#25D8F2]"
              >
                View Public Page <ExternalLink className="h-3.5 w-3.5" />
              </a>
            )}
          </div>
          <input value={headline} onChange={(e) => setHeadline(e.target.value)} placeholder="Headline (e.g., B.E. CSE Student & Full-Stack Builder)" className="w-full rounded-xl border border-[#d9d4fc] px-3 py-2 text-sm dark:bg-[#111230]" />
          <textarea rows={4} value={about} onChange={(e) => setAbout(e.target.value)} placeholder="Tell recruiters and mentors about yourself..." className="w-full rounded-xl border border-[#d9d4fc] px-3 py-2 text-sm dark:bg-[#111230]" />
          <label className="flex items-center gap-2 text-xs font-semibold">
            <input type="checkbox" checked={isPublic} onChange={(e) => setIsPublic(e.target.checked)} className="h-4 w-4 accent-[#34218A]" />
            Make my portfolio public at /p/{data?.slug || '...'}
          </label>
          <button onClick={() => updateMutation.mutate()} className="rounded-xl bg-[#34218A] px-5 py-2 text-xs font-bold text-white">
            Save Portfolio
          </button>
        </div>

        <div className="space-y-4">
          <div className="ollie-card p-5 space-y-3">
            <h3 className="text-sm font-bold text-[#17164B] dark:text-white">Projects ({data?.projects.length || 0})</h3>
            <div className="flex gap-2">
              <input value={projTitle} onChange={(e) => setProjTitle(e.target.value)} placeholder="Project title" className="flex-1 rounded-xl border border-[#d9d4fc] px-3 py-1.5 text-xs dark:bg-[#111230]" />
              <input value={projDesc} onChange={(e) => setProjDesc(e.target.value)} placeholder="Short summary" className="flex-1 rounded-xl border border-[#d9d4fc] px-3 py-1.5 text-xs dark:bg-[#111230]" />
              <button onClick={() => projTitle && addProj.mutate()} className="rounded-xl bg-[#34218A] px-3 py-1.5 text-white"><Plus className="h-4 w-4" /></button>
            </div>
            {(data?.projects || []).map((pr) => (
              <div key={pr.id} className="rounded-xl bg-[#F7F8FF] p-3 text-xs dark:bg-[#111230]">
                <strong>{pr.title}</strong> — {pr.description}
              </div>
            ))}
          </div>

          <div className="ollie-card p-5 space-y-3">
            <h3 className="text-sm font-bold text-[#17164B] dark:text-white">Certificates ({data?.certificates.length || 0})</h3>
            <div className="flex gap-2">
              <input value={certTitle} onChange={(e) => setCertTitle(e.target.value)} placeholder="Certificate title" className="flex-1 rounded-xl border border-[#d9d4fc] px-3 py-1.5 text-xs dark:bg-[#111230]" />
              <input value={certIssuer} onChange={(e) => setCertIssuer(e.target.value)} placeholder="Issuer" className="flex-1 rounded-xl border border-[#d9d4fc] px-3 py-1.5 text-xs dark:bg-[#111230]" />
              <button onClick={() => certTitle && certIssuer && addCert.mutate()} className="rounded-xl bg-[#34218A] px-3 py-1.5 text-white"><Plus className="h-4 w-4" /></button>
            </div>
            {(data?.certificates || []).map((c) => (
              <div key={c.id} className="rounded-xl bg-[#F7F8FF] p-3 text-xs dark:bg-[#111230]">
                <strong>{c.title}</strong> · {c.issuer}
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

export function PublicPortfolioPage() {
  const { slug } = useParams();
  const { data, isLoading, error } = useQuery({
    queryKey: ['public-portfolio', slug],
    queryFn: () => apiFetch<PortfolioData>(`/public/portfolio/${slug}`, { skipAuth: true }),
    enabled: Boolean(slug),
  });

  if (isLoading) return <div className="p-10 text-center text-sm text-[#74748F]">Loading portfolio...</div>;
  if (error || !data) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#F7F8FF] p-6">
        <div className="ollie-card p-8 text-center max-w-md">
          <h1 className="text-lg font-bold text-[#17164B]">Portfolio Not Found</h1>
          <p className="text-xs text-[#74748F] mt-2">This portfolio is either private or does not exist.</p>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#F7F8FF] py-12 px-4">
      <div className="max-w-3xl mx-auto space-y-6">
        <div className="ollie-card p-8 bg-gradient-to-br from-[#17164B] to-[#34218A] text-white">
          <h1 className="text-3xl font-extrabold">{data.full_name}</h1>
          <p className="text-[#25D8F2] font-medium mt-1">{data.headline}</p>
          {data.college && <p className="text-xs text-[#DCEBFF] mt-1">{data.college} {data.degree ? `· ${data.degree}` : ''}</p>}
          {data.about && <p className="text-sm text-[#EAE6FF] mt-4 leading-relaxed">{data.about}</p>}
        </div>

        {data.projects.length > 0 && (
          <div className="ollie-card p-6 space-y-3">
            <h2 className="text-lg font-bold text-[#17164B]">Projects</h2>
            {data.projects.map((p) => (
              <div key={p.id} className="border-t pt-3">
                <h3 className="text-sm font-bold text-[#17164B]">{p.title}</h3>
                <p className="text-xs text-[#74748F] mt-1">{p.description}</p>
              </div>
            ))}
          </div>
        )}

        {data.certificates.length > 0 && (
          <div className="ollie-card p-6 space-y-2">
            <h2 className="text-lg font-bold text-[#17164B]">Certificates</h2>
            {data.certificates.map((c) => (
              <p key={c.id} className="text-sm"><strong>{c.title}</strong> — {c.issuer}</p>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
