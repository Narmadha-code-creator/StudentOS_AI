import React, { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertCircle,
  CheckCircle2,
  CreditCard,
  Printer,
  RefreshCw,
  ShieldCheck,
  XCircle,
} from 'lucide-react';
import { apiFetch } from '../services/api';
import { OllieCompanion } from '../components/ollie/OllieMascot';

interface SubSummary {
  active_plan: { code: string; name: string; price_inr: number };
  is_paid: boolean;
  status: string;
  subscription: {
    subscription_id: string;
    plan_code: string;
    status: string;
    environment: string;
    payment_method_type?: string | null;
    amount_inr: number;
    current_period_end?: string | null;
    next_charge_at?: string | null;
    cancelled_at?: string | null;
    failure_reason?: string | null;
  } | null;
  usage: Record<string, { used: number; limit: number; period: string }>;
  cashfree: { environment: string; configured: boolean };
}

interface BillingHistory {
  transactions: Array<{
    id: string;
    subscription_id: string;
    cf_payment_id: string;
    amount_inr: number;
    payment_method?: string | null;
    status: string;
    billing_cycle_number: number;
    failure_reason?: string | null;
    paid_at?: string | null;
    created_at?: string | null;
    invoice?: { invoice_number: string; plan_code: string; issued_at?: string | null } | null;
  }>;
}

const USAGE_LABELS: Record<string, string> = {
  pdfs_per_month: 'Study Room PDFs (30d)',
  ai_chats_per_day: 'AI Tutor / Mentor Chats (24h)',
  quizzes_per_month: 'AI Quizzes (30d)',
  code_runs_per_day: 'CodeLab Executions (24h)',
  project_reviews_per_month: 'AI Project Reviews (30d)',
  roadmaps_total: 'Learning Roadmaps',
  resumes_total: 'Resumes',
  mock_interviews_per_month: 'Mock Interviews (30d)',
};

export function SubscriptionPage() {
  const qc = useQueryClient();
  const [params] = useSearchParams();
  const returnSubId = params.get('sub_id');
  const [banner, setBanner] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  const { data: subData, isLoading } = useQuery({
    queryKey: ['my-subscription'],
    queryFn: () => apiFetch<SubSummary>('/billing/subscription'),
  });

  const { data: history } = useQuery({
    queryKey: ['billing-history'],
    queryFn: () => apiFetch<BillingHistory>('/billing/history'),
  });

  const verifyMutation = useMutation({
    mutationFn: (id: string) =>
      apiFetch<{ verified: boolean; cashfree_status: string; status: string }>(
        `/billing/subscriptions/${id}/verify`,
        { method: 'POST' }
      ),
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ['my-subscription'] });
      qc.invalidateQueries({ queryKey: ['billing-history'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      setBanner({
        type: res.verified ? 'ok' : 'err',
        text: res.verified
          ? 'Payment verified with Cashfree! Your subscription is now active.'
          : `Cashfree status: ${res.cashfree_status || res.status}. Plan activates only after payment succeeds.`,
      });
    },
    onError: (err) => setBanner({ type: 'err', text: err instanceof Error ? err.message : 'Verification failed.' }),
  });

  const cancelMutation = useMutation({
    mutationFn: (id: string) =>
      apiFetch<{ cancelled: boolean; access_until?: string | null }>(`/billing/subscriptions/${id}/cancel`, {
        method: 'POST',
        body: JSON.stringify({ reason: 'Cancelled by student from Subscription page' }),
      }),
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ['my-subscription'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      setBanner({
        type: 'ok',
        text: res.access_until
          ? `Auto-renewal cancelled. Paid access continues until ${new Date(res.access_until).toLocaleDateString()}.`
          : 'Subscription cancelled.',
      });
    },
    onError: (err) => setBanner({ type: 'err', text: err instanceof Error ? err.message : 'Cancellation failed.' }),
  });

  // Automatically verify with Cashfree server APIs when returning from checkout
  useEffect(() => {
    if (returnSubId) {
      verifyMutation.mutate(returnSubId);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [returnSubId]);

  if (isLoading || !subData) {
    return <div className="ollie-card p-8 text-sm text-[#74748F]">Loading subscription details...</div>;
  }

  const sub = subData.subscription;

  return (
    <div className="space-y-6">
      <OllieCompanion
        compact
        message={`You're currently on the ${subData.active_plan.name} plan (₹${Math.round(subData.active_plan.price_inr)}/mo). Every usage meter reflects live database records.`}
        action={{ label: 'Compare Plans', to: '/pricing' }}
      />

      {banner && (
        <div
          className={`flex items-center gap-2 rounded-xl border px-4 py-3 text-xs font-medium ${
            banner.type === 'ok'
              ? 'border-[#22A06B]/40 bg-[#22A06B]/10 text-[#156945]'
              : 'border-[#E85D75]/40 bg-[#E85D75]/10 text-[#a1223a]'
          }`}
        >
          {banner.type === 'ok' ? <CheckCircle2 className="h-4 w-4 shrink-0" /> : <AlertCircle className="h-4 w-4 shrink-0" />}
          <span>{banner.text}</span>
        </div>
      )}

      <div className="grid lg:grid-cols-12 gap-6">
        <div className="lg:col-span-5 ollie-card p-6 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-extrabold text-[#17164B] dark:text-white flex items-center gap-2">
              <CreditCard className="h-5 w-5 text-[#6546D8]" /> Current Subscription
            </h2>
            <span className="rounded-full bg-[#EAE6FF] px-3 py-1 text-[11px] font-bold uppercase text-[#34218A]">
              {subData.status}
            </span>
          </div>

          <div>
            <p className="text-3xl font-extrabold text-[#17164B] dark:text-white">
              {subData.active_plan.name}
            </p>
            <p className="text-xs text-[#74748F] mt-0.5">
              ₹{Math.round(subData.active_plan.price_inr)} / month · Cashfree ({subData.cashfree.environment})
            </p>
          </div>

          {sub && (
            <div className="rounded-xl bg-[#F7F8FF] dark:bg-[#111230] p-3.5 text-xs space-y-1.5">
              <p><strong>Subscription ID:</strong> <code>{sub.subscription_id}</code></p>
              {sub.payment_method_type && <p><strong>Payment Method:</strong> {sub.payment_method_type.toUpperCase()}</p>}
              {sub.current_period_end && (
                <p><strong>Period Ends:</strong> {new Date(sub.current_period_end).toLocaleDateString('en-IN')}</p>
              )}
              {sub.next_charge_at && sub.status === 'active' && (
                <p><strong>Next Auto-Renewal:</strong> {new Date(sub.next_charge_at).toLocaleDateString('en-IN')}</p>
              )}
              {sub.failure_reason && (
                <p className="text-[#a1223a]"><strong>Last Issue:</strong> {sub.failure_reason}</p>
              )}
            </div>
          )}

          <div className="flex flex-wrap gap-2 pt-1">
            <Link
              to="/pricing"
              className="rounded-xl bg-[#34218A] px-4 py-2 text-xs font-bold text-white hover:bg-[#6546D8]"
            >
              {subData.is_paid ? 'Change Plan' : 'Upgrade Plan'}
            </Link>

            {sub && (
              <button
                onClick={() => verifyMutation.mutate(sub.subscription_id)}
                disabled={verifyMutation.isPending}
                className="inline-flex items-center gap-1 rounded-xl border border-[#d9d4fc] px-3 py-2 text-xs font-semibold hover:bg-[#EAE6FF]"
              >
                <RefreshCw className="h-3.5 w-3.5" /> Verify Status
              </button>
            )}

            {sub && ['active', 'initialized', 'bank_approval_pending', 'past_due', 'on_hold'].includes(sub.status) && (
              <button
                onClick={() => {
                  if (window.confirm('Cancel automatic renewal? This action cannot be undone with Cashfree.')) {
                    cancelMutation.mutate(sub.subscription_id);
                  }
                }}
                disabled={cancelMutation.isPending}
                className="inline-flex items-center gap-1 rounded-xl border border-[#E85D75]/50 px-3 py-2 text-xs font-semibold text-[#a1223a] hover:bg-[#E85D75]/10"
              >
                <XCircle className="h-3.5 w-3.5" /> Cancel Subscription
              </button>
            )}
          </div>
        </div>

        {/* Live Entitlement Usage Meters */}
        <div className="lg:col-span-7 ollie-card p-6 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-extrabold text-[#17164B] dark:text-white flex items-center gap-2">
              <ShieldCheck className="h-5 w-5 text-[#22A06B]" /> Module Usage & Limits
            </h2>
          </div>

          <div className="grid sm:grid-cols-2 gap-4">
            {Object.entries(subData.usage || {}).map(([key, entry]) => {
              const unlimited = entry.limit === -1;
              const pct = unlimited ? 0 : Math.min(100, Math.round((entry.used / Math.max(1, entry.limit)) * 100));
              return (
                <div key={key} className="space-y-1">
                  <div className="flex justify-between text-xs">
                    <span className="font-semibold">{USAGE_LABELS[key] || key}</span>
                    <span className="text-[#74748F]">
                      {entry.used} / {unlimited ? '∞' : entry.limit}
                    </span>
                  </div>
                  <div className="h-2 rounded-full bg-[#EAE6FF] overflow-hidden">
                    <div
                      className={`h-full rounded-full ${pct >= 90 ? 'bg-[#E85D75]' : 'bg-[#6546D8]'}`}
                      style={{ width: `${unlimited ? 8 : pct}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* Payment History & Receipts */}
      <div className="ollie-card p-6 space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-extrabold text-[#17164B] dark:text-white">Payment History & Invoices</h2>
          <button
            onClick={() => window.print()}
            className="no-print inline-flex items-center gap-1 rounded-xl border border-[#d9d4fc] px-3 py-1.5 text-xs font-semibold"
          >
            <Printer className="h-3.5 w-3.5" /> Print History
          </button>
        </div>

        {!history || history.transactions.length === 0 ? (
          <p className="text-xs text-[#74748F]">No verified payment transactions recorded yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-[#e6e4fa] text-[#74748F] dark:border-[#2b2d63]">
                  <th className="py-2 pr-4">Date</th>
                  <th className="py-2 pr-4">Invoice</th>
                  <th className="py-2 pr-4">Cycle</th>
                  <th className="py-2 pr-4">Method</th>
                  <th className="py-2 pr-4">Amount</th>
                  <th className="py-2">Status</th>
                </tr>
              </thead>
              <tbody>
                {history.transactions.map((t) => (
                  <tr key={t.id} className="border-b border-[#f0eeff] dark:border-[#2b2d63]">
                    <td className="py-2.5 pr-4">{t.created_at ? new Date(t.created_at).toLocaleDateString('en-IN') : '-'}</td>
                    <td className="py-2.5 pr-4 font-mono">{t.invoice?.invoice_number || '-'}</td>
                    <td className="py-2.5 pr-4">#{t.billing_cycle_number}</td>
                    <td className="py-2.5 pr-4 uppercase">{t.payment_method || '-'}</td>
                    <td className="py-2.5 pr-4 font-bold">₹{t.amount_inr.toFixed(2)}</td>
                    <td className="py-2.5">
                      <span
                        className={`rounded-full px-2 py-0.5 text-[11px] font-bold uppercase ${
                          t.status === 'success'
                            ? 'bg-[#22A06B]/15 text-[#156945]'
                            : t.status === 'failed'
                            ? 'bg-[#E85D75]/15 text-[#a1223a]'
                            : 'bg-[#EAE6FF] text-[#34218A]'
                        }`}
                      >
                        {t.status}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
