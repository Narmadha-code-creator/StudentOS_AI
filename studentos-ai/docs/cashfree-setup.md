# Cashfree Subscriptions Setup Guide (StudentOS AI)

## Verified API & SDK References (2025-01-01)
- **Sandbox Base URL:** `https://sandbox.cashfree.com/pg`
- **Production Base URL:** `https://api.cashfree.com/pg` (blocked unless `CASHFREE_ENVIRONMENT=production` **and** `CASHFREE_ALLOW_LIVE=true`)
- **API Version Header:** `x-api-version: 2025-01-01`
- **Endpoints Used:**
  - `POST /pg/subscriptions` — create recurring monthly mandate (`upi`, `card`, `enach`)
  - `GET /pg/subscriptions/{subscription_id}` — verify authoritative subscription status
  - `GET /pg/subscriptions/{subscription_id}/payments` — reconcile verified payments
  - `POST /pg/subscriptions/{subscription_id}/manage` (`action: "CANCEL"`) — irreversible cancellation
- **Frontend Checkout SDK:** `https://sdk.cashfree.com/js/v3/cashfree.js` via `cashfree.subscriptionsCheckout({ subsSessionId, redirectTarget })`
- **Webhook Signature Verification:** `base64(HMAC-SHA256(secret, x-webhook-timestamp + raw_body_bytes))` verified with `hmac.compare_digest` + replay window tolerance (default `300s`).

---

## Supported Recurring Payment Methods & Limits (India)
- **UPI AutoPay (`upi`):** GPay, PhonePe, Paytm, BHIM, etc. Standard RBI/NPCI AFA-free recurring limit up to **₹15,000** (StudentOS plans are ₹99 and ₹199/mo — well within limit).
- **Recurring Cards (`card`):** Domestic Visa/Mastercard/RuPay Standing Instructions (SI). Up to **₹15,000** without additional OTP per cycle after initial mandate & pre-debit notification.
- **eNACH (`enach`):** Optional bank-account digital mandate across 50+ Indian banks.

## Indicative Transaction Charges (verify current Cashfree merchant agreement)
- **Setup / AMC:** ₹0 on standard plans.
- **UPI / UPI AutoPay:** Typically 0% MDR (confirm if any flat mandate/platform fee applies to your account agreement).
- **Domestic Cards & Net Banking:** ~1.95%–2.0% per successful transaction.
- **International Cards:** ~2.95%–2.99%.
- **GST:** **18% GST** applies on all Cashfree gateway/service fees.

## Eligibility Requirements for Live Payments in India
1. Registered Indian business entity (Proprietorship, LLP, Pvt Ltd, etc.) with PAN, registration proof, and business bank account.
2. Verified KYC of proprietor/directors.
3. Live public website/app displaying: **Terms & Conditions, Privacy Policy, Pricing, Refund/Cancellation Policy, and Contact Details**.
4. Merchant activation specifically for **Cashfree Subscriptions** inside the Cashfree dashboard.

---

## Step-by-Step Sandbox Configuration
1. Sign up / log in at https://merchant.cashfree.com/merchants/login and switch to **Test / Sandbox** mode.
2. Go to **Developers → API Keys** and generate your Sandbox `Client ID` and `Client Secret`.
3. Add them to `backend/.env` (NEVER to `frontend/.env`!):
   ```env
   CASHFREE_ENVIRONMENT=sandbox
   CASHFREE_CLIENT_ID=your_sandbox_client_id
   CASHFREE_CLIENT_SECRET=your_sandbox_client_secret
   CASHFREE_WEBHOOK_SECRET=your_sandbox_client_secret
   CASHFREE_API_VERSION=2025-01-01
   CASHFREE_RETURN_URL=http://localhost:5173/subscription?sub_id={subscription_id}
   CASHFREE_ALLOW_LIVE=false
   ```
4. Expose your local backend for webhook testing (e.g. ngrok / Cloudflare Tunnel), then configure webhook URL inside **Cashfree Dashboard → Developers → Webhooks → Subscriptions**:
   ```
   https://<your-public-backend>/api/v1/billing/webhooks/cashfree
   ```
   Enable events:
   - `SUBSCRIPTION_STATUS_CHANGED`
   - `SUBSCRIPTION_AUTH_STATUS`
   - `SUBSCRIPTION_PAYMENT_SUCCESS`
   - `SUBSCRIPTION_PAYMENT_FAILED`
   - `SUBSCRIPTION_PAYMENT_CANCELLED`
   - `SUBSCRIPTION_REFUND_STATUS`
5. Run `supabase/migrations/0002_cashfree_billing_rls.sql` in **Supabase Dashboard → SQL Editor** after tables exist.

## Remaining Limitations
- Live Cashfree API calls cannot be tested until real Sandbox credentials are provided in `backend/.env`.
- GST invoice PDF download currently uses browser **Print / Save PDF**; automated GST-compliant e-invoicing with HSN/SAC & GSTIN requires CA review and business registration details.
- Plan changes (mid-cycle proration between Premium ₹99 and Pro ₹199) are not automated yet — cancel current mandate and subscribe to the new tier, or extend after live testing.
