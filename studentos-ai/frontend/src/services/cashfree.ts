// Official Cashfree JS SDK v3 loader for Subscriptions Checkout
// Reference: https://www.cashfree.com/docs/payments/subscription/integrate-using-checkout
// Loads https://sdk.cashfree.com/js/v3/cashfree.js on demand so zero secrets ever touch the bundle.

const CASHFREE_SDK_URL = 'https://sdk.cashfree.com/js/v3/cashfree.js';

interface CashfreeCheckoutResult {
  error?: { message?: string; code?: string };
  redirect?: boolean;
}

interface CashfreeInstance {
  subscriptionsCheckout: (options: {
    subsSessionId: string;
    redirectTarget?: '_self' | '_blank';
  }) => Promise<CashfreeCheckoutResult>;
}

declare global {
  interface Window {
    Cashfree?: (config: { mode: 'sandbox' | 'production' }) => CashfreeInstance;
  }
}

let sdkLoadPromise: Promise<void> | null = null;

export function loadCashfreeSdk(): Promise<void> {
  if (typeof window === 'undefined') return Promise.reject(new Error('Window unavailable'));
  if (window.Cashfree) return Promise.resolve();
  if (sdkLoadPromise) return sdkLoadPromise;

  sdkLoadPromise = new Promise<void>((resolve, reject) => {
    const existing = document.querySelector<HTMLScriptElement>(`script[src="${CASHFREE_SDK_URL}"]`);
    if (existing) {
      existing.addEventListener('load', () => resolve(), { once: true });
      existing.addEventListener('error', () => reject(new Error('Failed to load Cashfree SDK')), { once: true });
      return;
    }
    const script = document.createElement('script');
    script.src = CASHFREE_SDK_URL;
    script.async = true;
    script.onload = () => resolve();
    script.onerror = () => {
      sdkLoadPromise = null;
      reject(new Error('Unable to load official Cashfree Checkout SDK. Check your internet connection.'));
    };
    document.head.appendChild(script);
  });

  return sdkLoadPromise;
}

export async function openCashfreeSubscriptionCheckout(params: {
  subsSessionId: string;
  environment: 'sandbox' | 'production';
  redirectTarget?: '_self' | '_blank';
}): Promise<CashfreeCheckoutResult> {
  await loadCashfreeSdk();
  if (!window.Cashfree) {
    throw new Error('Cashfree JS SDK did not initialize properly.');
  }
  const cashfree = window.Cashfree({ mode: params.environment });
  return cashfree.subscriptionsCheckout({
    subsSessionId: params.subsSessionId,
    redirectTarget: params.redirectTarget ?? '_self',
  });
}
