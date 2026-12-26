from __future__ import annotations

import base64
import hashlib
import hmac
import time
from typing import Any, Optional

import httpx

from app.core.config import get_settings
from app.integrations.ai.adapter import IntegrationNotConfiguredError


class CashfreeAPIError(RuntimeError):
    """Raised when Cashfree API returns a non-2xx error response."""

    def __init__(self, status_code: int, message: str, payload: Any = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.payload = payload


class CashfreeAdapter:
    """
    Official Cashfree Subscriptions REST API adapter (API version 2025-01-01).
    Sandbox-first safety: refuses production endpoints unless BOTH
    CASHFREE_ENVIRONMENT=production AND CASHFREE_ALLOW_LIVE=true.
    Never fakes payments, mandates, or subscription statuses.
    """

    def __init__(self) -> None:
        pass

    @property
    def settings(self):
        return get_settings()

    @property
    def is_configured(self) -> bool:
        return self.settings.cashfree_configured

    @property
    def environment(self) -> str:
        return "production" if self.settings.cashfree_is_production else "sandbox"

    def status(self) -> dict[str, Any]:
        env = self.environment
        return {
            "provider": "cashfree",
            "environment": env,
            "api_version": self.settings.cashfree_api_version,
            "configured": self.is_configured,
            "live_enabled": self.settings.cashfree_is_production,
            "supported_methods": ["upi", "card", "enach"],
            "note": (
                f"Cashfree Subscriptions configured in {env} mode."
                if self.is_configured
                else "Set CASHFREE_CLIENT_ID and CASHFREE_CLIENT_SECRET in backend/.env (use Sandbox keys first)."
            ),
        }

    def _headers(self) -> dict[str, str]:
        if not self.is_configured:
            raise IntegrationNotConfiguredError(
                "Cashfree Subscriptions is not configured. Set CASHFREE_CLIENT_ID and CASHFREE_CLIENT_SECRET in backend/.env."
            )
        if self.settings.cashfree_environment.lower() == "production" and not self.settings.cashfree_allow_live:
            raise IntegrationNotConfiguredError(
                "Live Cashfree payments are disabled for safety. Complete merchant verification and sandbox testing, then set CASHFREE_ALLOW_LIVE=true."
            )
        return {
            "Content-Type": "application/json",
            "x-api-version": self.settings.cashfree_api_version,
            "x-client-id": self.settings.cashfree_client_id,
            "x-client-secret": self.settings.cashfree_client_secret,
        }

    async def create_subscription(
        self,
        *,
        subscription_id: str,
        customer_name: str,
        customer_email: str,
        customer_phone: str,
        plan_name: str,
        plan_amount_inr: float,
        plan_max_amount_inr: float,
        return_url: str,
        plan_note: str = "",
        payment_methods: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        """
        Calls POST /pg/subscriptions (API version 2025-01-01).
        Supports UPI AutoPay ('upi'), recurring Cards ('card'), and eNACH ('enach') where eligible.
        """
        methods = payment_methods or ["upi", "card", "enach"]
        payload = {
            "subscription_id": subscription_id,
            "customer_details": {
                "customer_name": (customer_name or "Student")[:100],
                "customer_email": customer_email,
                "customer_phone": customer_phone,
            },
            "plan_details": {
                "plan_name": plan_name[:40],
                "plan_type": "PERIODIC",
                "plan_amount": round(float(plan_amount_inr), 2),
                "plan_max_amount": round(float(plan_max_amount_inr), 2),
                "plan_max_cycles": 60,
                "plan_intervals": 1,
                "plan_currency": "INR",
                "plan_interval_type": "MONTH",
                "plan_note": plan_note or f"StudentOS AI {plan_name} monthly subscription",
            },
            "authorization_details": {
                "authorization_amount": round(float(plan_amount_inr), 2),
                "authorization_amount_refund": False,
                "payment_methods": methods,
            },
            "subscription_meta": {
                "return_url": return_url,
                "notification_channel": ["EMAIL", "SMS"],
            },
        }
        url = f"{self.settings.cashfree_base_url}/subscriptions"
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(url, headers=self._headers(), json=payload)
        if resp.status_code >= 400:
            err_body = _safe_json(resp)
            msg = (err_body.get("message") if isinstance(err_body, dict) else None) or resp.text[:400]
            raise CashfreeAPIError(resp.status_code, f"Cashfree create subscription failed: {msg}", err_body)
        return resp.json()

    async def fetch_subscription(self, subscription_id: str) -> dict[str, Any]:
        """Calls GET /pg/subscriptions/{subscription_id} to verify authoritative status server-side."""
        url = f"{self.settings.cashfree_base_url}/subscriptions/{subscription_id}"
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(url, headers=self._headers())
        if resp.status_code >= 400:
            err_body = _safe_json(resp)
            msg = (err_body.get("message") if isinstance(err_body, dict) else None) or resp.text[:400]
            raise CashfreeAPIError(resp.status_code, f"Cashfree fetch subscription failed: {msg}", err_body)
        return resp.json()

    async def fetch_subscription_payments(self, subscription_id: str) -> list[dict[str, Any]]:
        """Calls GET /pg/subscriptions/{subscription_id}/payments for authoritative payment reconciliation."""
        url = f"{self.settings.cashfree_base_url}/subscriptions/{subscription_id}/payments"
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(url, headers=self._headers())
        if resp.status_code == 404:
            return []
        if resp.status_code >= 400:
            err_body = _safe_json(resp)
            msg = (err_body.get("message") if isinstance(err_body, dict) else None) or resp.text[:400]
            raise CashfreeAPIError(resp.status_code, f"Cashfree fetch payments failed: {msg}", err_body)
        data = resp.json()
        return data if isinstance(data, list) else data.get("payments", [])

    async def cancel_subscription(self, subscription_id: str) -> dict[str, Any]:
        """Calls POST /pg/subscriptions/{subscription_id}/manage with action='CANCEL' (irreversible)."""
        url = f"{self.settings.cashfree_base_url}/subscriptions/{subscription_id}/manage"
        payload = {
            "subscription_id": subscription_id,
            "action": "CANCEL",
        }
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(url, headers=self._headers(), json=payload)
        if resp.status_code >= 400:
            err_body = _safe_json(resp)
            msg = (err_body.get("message") if isinstance(err_body, dict) else None) or resp.text[:400]
            raise CashfreeAPIError(resp.status_code, f"Cashfree cancel subscription failed: {msg}", err_body)
        return resp.json()

    def verify_webhook_signature(
        self,
        raw_body: bytes,
        signature: Optional[str],
        timestamp: Optional[str],
        enforce_timestamp_freshness: bool = True,
    ) -> tuple[bool, str]:
        """
        Verify Cashfree webhook HMAC-SHA256 signature against EXACT raw request bytes:
          base64(HMAC-SHA256(secret, timestamp + raw_body))
        Uses hmac.compare_digest for constant-time comparison and checks replay freshness.
        """
        secret = self.settings.resolved_cashfree_webhook_secret
        if not secret:
            return False, "Cashfree webhook secret is not configured on the server."
        if not signature or not timestamp:
            return False, "Missing required x-webhook-signature or x-webhook-timestamp header."

        if enforce_timestamp_freshness:
            try:
                ts_val = int(timestamp)
                # Cashfree timestamps may be in ms (13 digits) or seconds (10 digits)
                ts_seconds = ts_val / 1000.0 if ts_val > 10_000_000_000 else float(ts_val)
                if abs(time.time() - ts_seconds) > self.settings.cashfree_webhook_tolerance_seconds:
                    return False, "Webhook timestamp is outside the allowed replay tolerance window."
            except ValueError:
                return False, "Invalid x-webhook-timestamp header format."

        signed_payload = timestamp.encode("utf-8") + raw_body
        digest = hmac.new(secret.encode("utf-8"), signed_payload, hashlib.sha256).digest()
        expected_signature = base64.b64encode(digest).decode("utf-8")
        if not hmac.compare_digest(expected_signature, signature.strip()):
            return False, "Invalid webhook signature."
        return True, "ok"


def _safe_json(resp: httpx.Response) -> Any:
    try:
        return resp.json()
    except Exception:
        return None


def compute_webhook_event_id(timestamp: str, event_type: str, subscription_id: str, payment_id: str, raw_body: bytes) -> str:
    """Deterministic idempotency key for Cashfree webhook deliveries."""
    body_hash = hashlib.sha256(raw_body).hexdigest()[:20]
    raw_key = f"{event_type}:{subscription_id}:{payment_id}:{timestamp}:{body_hash}"
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


cashfree_adapter = CashfreeAdapter()
