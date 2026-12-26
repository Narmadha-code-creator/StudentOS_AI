import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useMutation, useQuery } from '@tanstack/react-query';
import { AlertCircle, Check, CreditCard, ShieldCheck, Smartphone, Sparkles } from 'lucide-react';
import { apiFetch } from '../services/api';
import { openCashfreeSubscriptionCheckout } from '../services/cashfree';
import { useAuth } from '../hooks/useAuth';
import { OllieCompanion } from '../components/ollie/OllieMascot';

interface PlanItem {
  code: 'free' | 'premium' | 'pro';
  name: string;
  price_inr: number;
  currency: string;
  billing_interval: string;
  description: string;
  features: string[];
}

interface PlansResponse {
  cashfree: {
    provider: string;
    environment: 'sandbox' | 'production';
    configured: boolean;
    live_enabled: boolean;
    supported_methods: string[];
    note: string;
  };
  plans: PlanItem[];
}

export function PricingPage() {
  const { session, profile } = useAuth();
  const navigate = useNavigate();
  const [selectedPlan, setSelectedPlan] = useState<'premium' | 'pro' | null>(null);
  const [phone, setPhone] = useState('');
  const [methods, setMethods] = useState<string[]>(['upi', 'card']);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const { data } = useQuery({
    queryKey: ['billing-plans'],
    queryFn: () => apiFetch<PlansResponse>('/billing/plans', { skipAuth: true }),
  });

  const { data: mySub } = useQuery({
    queryKey: ['my-subscription'],
    queryFn: () => apiFetch<{ active_plan: { code: string } }>('/billing/subscription'),
    enabled: Boolean(session),
  });

  const createSub = useMutation({
    mutationFn: (planCode: 'premium' | 'pro') =>
      apiFetch<{
        subscription_id: string;
        subscription_session_id: string;
        environment: 'sandbox' | 'production';
      }>('/billing/subscriptions/create', {
        method: 'POST',
        body: JSON.stringify({
          plan_code: planCode,
          customer_phone: phone.trim(),
          payment_methods: methods,
        }),
      }),
    onSuccess: async (res) => {
      try {
        if (!res.subscription_session_id) {
          throw new Error('Cashfree did not return a valid subscription session ID.');
        }
        const checkoutResult = await openCashfreeSubscriptionCheckout({
          subsSessionId: res.subscription_session_id,
          environment: res.environment,
          redirectTarget: '_self',
        });
        if (checkoutResult?.error?.message) {
          setErrorMsg(checkoutResult.error.message);
        }
      } catch (err) {
        setErrorMsg(err instanceof Error ? err.message : 'Could not open Cashfree checkout.');
      }
    },
    onError: (err) => setErrorMsg(err instanceof Error ? err.message : 'Unable to start subscription.'),
  });

  const currentCode = mySub?.active_plan?.code || (session ? 'free' : null);

  const handleChoose = (plan: PlanItem) => {
    setErrorMsg(null);
    if (plan.code === 'free') {
      navigate(session ? '/dashboard' : '/auth');
      return;
    }
    if (!session) {
      navigate('/auth');
      return;
    }
    setSelectedPlan(plan.code);
  };

  const toggleMethod = (m: string) => {
    setMethods((prev) => (prev.includes(m) ? prev.filter((x) => x !== m) : [...prev, m]));
  };

  return (
    <div className="space-y-6">
      {!session && (
        <div className="flex items-center justify-between border-b border-[#e6e4fa] pb-4">
          <Link to="/" className="text-lg font-extrabold text-[#17164B]">
            StudentOS <span className="text-[#6546D8]">AI</span>
          </Link>
          <div className="flex gap-3">
            <Link to="/auth" className="rounded-xl px-4 py-2 text-xs font-semibold text-[#17164B] hover:bg-[#EAE6FF]">
              Sign In
            </Link>
            <Link to="/" className="rounded-xl border border-[#d9d4fc] px-4 py-2 text-xs font-semibold">
              Home
            </Link>
          </div>
        </div>
      )}

      <OllieCompanion
        compact
        message="Choose a plan that matches your semester goals! Paid plans use automatic monthly billing via Cashfree Subscriptions (UPI AutoPay & recurring cards where eligible). Zero hidden charges."
      />

      {data && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-[#d9d4fc] bg-[#DCEBFF]/50 px-4 py-3 text-xs text-[#17164B] dark:border-[#343875] dark:bg-[#1f2650] dark:text-[#DCEBFF]">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-[#22A06B] shrink-0" />
            <span>
              <strong>Cashfree Mode:</strong>{' '}
              <span className="uppercase font-bold text-[#34218A] dark:text-[#FFC247]">
                {data.cashfree.environment}
              </span>{' '}
              · {data.cashfree.configured ? 'Connected' : 'Credentials pending in backend/.env'}
            </span>
          </div>
          <div className="flex items-center gap-3 text-[11px]">
            <span className="inline-flex items-center gap-1"><Smartphone className="h-3.5 w-3.5" /> UPI AutoPay</span>
            <span className="inline-flex items-center gap-1"><CreditCard className="h-3.5 w-3.5" /> Cards / eNACH</span>
          </div>
        </div>
      )}

      {errorMsg && (
        <div className="flex items-start gap-2 rounded-xl border border-[#E85D75]/40 bg-[#E85D75]/10 px-4 py-3 text-xs text-[#a1223a]">
          <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
          <span>{errorMsg}</span>
        </div>
      )}

      <div className="grid md:grid-cols-3 gap-6">
        {(data?.plans || []).map((plan) => {
          const isPopular = plan.code === 'premium';
          const isCurrent = currentCode === plan.code;
          return (
            <div
              key={plan.code}
              className={`ollie-card p-6 flex flex-col justify-between relative ${
                isPopular ? 'border-2 border-[#6546D8] shadow-xl' : ''
              }`}
            >
              {isPopular && (
                <span className="absolute -top-3 left-1/2 -translate-x-1/2 inline-flex items-center gap-1 rounded-full bg-[#FFC247] px-3 py-0.5 text-[11px] font-extrabold text-[#17164B] shadow">
                  <Sparkles className="h-3 w-3" /> Most Popular
                </span>
              )}

              <div>
                <div className="flex items-center justify-between">
                  <h2 className="text-lg font-extrabold text-[#17164B] dark:text-white">{plan.name}</h2>
                  {isCurrent && (
                    <span className="rounded-full bg-[#22A06B]/15 px-2.5 py-0.5 text-[11px] font-bold text-[#156945]">
                      Current Plan
                    </span>
                  )}
                </div>
                <p className="text-xs text-[#74748F] mt-1">{plan.description}</p>

                <div className="mt-5 flex items-baseline gap-1">
                  <span className="text-4xl font-extrabold text-[#17164B] dark:text-white">
                    ₹{Math.round(plan.price_inr)}
                  </span>
                  <span className="text-xs font-medium text-[#74748F]">/month</span>
                </div>

                <ul className="mt-5 space-y-2.5 text-xs">
                  {plan.features.map((feat) => (
                    <li key={feat} className="flex items-start gap-2">
                      <Check className="h-4 w-4 text-[#22A06B] shrink-0 mt-0.5" />
                      <span>{feat}</span>
                    </li>
                  ))}
                </ul>
              </div>

              <button
                onClick={() => handleChoose(plan)}
                disabled={isCurrent}
                className={`mt-6 w-full rounded-xl py-3 text-sm font-bold transition disabled:opacity-50 ${
                  isPopular
                    ? 'bg-[#34218A] text-white hover:bg-[#6546D8]'
                    : plan.code === 'pro'
                    ? 'bg-[#17164B] text-white hover:bg-[#34218A]'
                    : 'border border-[#d9d4fc] text-[#17164B] hover:bg-[#EAE6FF] dark:text-white'
                }`}
              >
                {isCurrent
                  ? 'Active Plan'
                  : plan.code === 'free'
                  ? 'Start Free'
                  : `Subscribe to ${plan.name} — ₹${Math.round(plan.price_inr)}/mo`}
              </button>
            </div>
          );
        })}
      </div>

      {/* Checkout Details Modal */}
      {selectedPlan && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#17164B]/60 p-4 backdrop-blur-sm">
          <div className="w-full max-w-md rounded-3xl border border-[#e6e4fa] bg-white p-6 shadow-2xl dark:border-[#343875] dark:bg-[#17183c]">
            <h3 className="text-lg font-extrabold text-[#17164B] dark:text-white">
              Set up {selectedPlan.toUpperCase()} Auto-Renewal
            </h3>
            <p className="text-xs text-[#74748F] mt-1">
              Cashfree requires a valid 10-digit Indian mobile number for recurring mandate notifications (UPI AutoPay / Card / eNACH).
              Your plan activates ONLY after verified payment confirmation.
            </p>

            <form
              onSubmit={(e) => {
                e.preventDefault();
                setErrorMsg(null);
                createSub.mutate(selectedPlan);
              }}
              className="mt-4 space-y-4"
            >
              <div>
                <label className="block text-xs font-semibold mb-1">Account Email</label>
                <input
                  disabled
                  value={profile?.email || ''}
                  className="w-full rounded-xl border border-[#e6e4fa] bg-[#F7F8FF] px-3 py-2 text-xs text-[#74748F] dark:bg-[#111230]"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold mb-1">Mobile Number (for Cashfree mandate alerts)</label>
                <input
                  required
                  type="tel"
                  pattern="[0-9+]{10,14}"
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  placeholder="9876543210"
                  className="w-full rounded-xl border border-[#d9d4fc] bg-[#F7F8FF] px-3 py-2.5 text-sm outline-none focus:border-[#6546D8] dark:bg-[#111230]"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold mb-1.5">Preferred Recurring Methods</label>
                <div className="flex flex-wrap gap-2">
                  {[
                    { id: 'upi', label: 'UPI AutoPay' },
                    { id: 'card', label: 'Card SI' },
                    { id: 'enach', label: 'eNACH' },
                  ].map((m) => (
                    <button
                      type="button"
                      key={m.id}
                      onClick={() => toggleMethod(m.id)}
                      className={`rounded-xl border px-3 py-1.5 text-xs font-semibold ${
                        methods.includes(m.id)
                          ? 'border-[#6546D8] bg-[#EAE6FF] text-[#17164B]'
                          : 'border-[#e6e4fa] text-[#74748F]'
                      }`}
                    >
                      {m.label}
                    </button>
                  ))}
                </div>
              </div>

              <div className="flex items-center justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setSelectedPlan(null)}
                  className="rounded-xl border border-[#d9d4fc] px-4 py-2 text-xs font-semibold"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={createSub.isPending || methods.length === 0}
                  className="rounded-xl bg-[#34218A] px-5 py-2 text-xs font-bold text-white hover:bg-[#6546D8] disabled:opacity-50"
                >
                  {createSub.isPending ? 'Connecting to Cashfree...' : 'Proceed to Cashfree Checkout'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      <div className="ollie-card p-5 text-xs text-[#74748F] space-y-1.5">
        <p className="font-bold text-[#17164B] dark:text-white">Billing & Regulatory Notes</p>
        <p>• Recurring payments via UPI AutoPay and Cards follow RBI/NPCI e-mandate guidelines (pre-debit notifications & ≤₹15,000 AFA-free limits).</p>
        <p>• Applicable gateway fees and 18% GST apply to merchant settlement charges as per Cashfree's current schedule.</p>
        <p>• You can cancel auto-renewal anytime from the Subscription page; paid access continues until the end of your current billing cycle.</p>
      </div>
    </div>
  );
}
