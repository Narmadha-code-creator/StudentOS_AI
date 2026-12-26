from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import tempfile
import time
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import jwt
import pytest
from fastapi.testclient import TestClient

_TMP_DIR = tempfile.mkdtemp(prefix="studentos_billing_test_")
TEST_DB = os.path.join(_TMP_DIR, "billing_test.db")
TEST_JWT_SECRET = "unit-test-only-billing-jwt-secret-123456"
TEST_CF_SECRET = "cf_sandbox_test_secret_not_real_999"

os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB}"
os.environ["SUPABASE_URL"] = "https://example-test.supabase.co"
os.environ["SUPABASE_JWT_SECRET"] = TEST_JWT_SECRET
os.environ["STORAGE_BACKEND"] = "local_dev_only"
os.environ["LOCAL_STORAGE_DIR"] = os.path.join(_TMP_DIR, "storage")
os.environ["ADMIN_EMAILS"] = "admin@studentos.test"
os.environ["CASHFREE_ENVIRONMENT"] = "sandbox"
os.environ["CASHFREE_CLIENT_ID"] = ""
os.environ["CASHFREE_CLIENT_SECRET"] = ""
os.environ["CASHFREE_ALLOW_LIVE"] = "false"

from app.core.config import get_settings
from app.core.database import get_session_factory, reset_engine
from app.main import create_app
from app.models.billing import UserSubscription

get_settings.cache_clear()
reset_engine()


def _make_token(user_id: str, email: str, full_name: str = "Billing Student") -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "email": email,
        "iss": "https://example-test.supabase.co/auth/v1",
        "exp": int((now + timedelta(hours=1)).timestamp()),
        "user_metadata": {"full_name": full_name},
    }
    return jwt.encode(payload, TEST_JWT_SECRET, algorithm="HS256")


def _sign_webhook(raw_body: bytes, secret: str, timestamp_ms: int | None = None) -> tuple[str, str]:
    ts = str(timestamp_ms if timestamp_ms is not None else int(time.time() * 1000))
    digest = hmac.new(secret.encode("utf-8"), ts.encode("utf-8") + raw_body, hashlib.sha256).digest()
    sig = base64.b64encode(digest).decode("utf-8")
    return sig, ts


@pytest.fixture(scope="module")
def client():
    os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB}"
    os.environ["SUPABASE_URL"] = "https://example-test.supabase.co"
    os.environ["SUPABASE_JWT_SECRET"] = TEST_JWT_SECRET
    os.environ["STORAGE_BACKEND"] = "local_dev_only"
    os.environ["LOCAL_STORAGE_DIR"] = os.path.join(_TMP_DIR, "storage")
    os.environ["ADMIN_EMAILS"] = "admin@studentos.test"
    os.environ["CASHFREE_ENVIRONMENT"] = "sandbox"
    os.environ["CASHFREE_ALLOW_LIVE"] = "false"
    get_settings.cache_clear()
    reset_engine()
    app = create_app()
    with TestClient(app) as c:
        yield c


def _enable_sandbox_keys():
    os.environ["CASHFREE_CLIENT_ID"] = "TEST_CLIENT_ID_123"
    os.environ["CASHFREE_CLIENT_SECRET"] = TEST_CF_SECRET
    os.environ["CASHFREE_WEBHOOK_SECRET"] = TEST_CF_SECRET
    os.environ["CASHFREE_ENVIRONMENT"] = "sandbox"
    os.environ["CASHFREE_ALLOW_LIVE"] = "false"
    get_settings.cache_clear()


def _disable_sandbox_keys():
    os.environ["CASHFREE_CLIENT_ID"] = ""
    os.environ["CASHFREE_CLIENT_SECRET"] = ""
    os.environ["CASHFREE_WEBHOOK_SECRET"] = ""
    get_settings.cache_clear()


def test_plans_catalog_and_unconfigured_cashfree_blocks_fake_checkout(client: TestClient):
    _disable_sandbox_keys()
    r = client.get("/api/v1/billing/plans")
    assert r.status_code == 200
    body = r.json()
    prices = {p["code"]: p["price_inr"] for p in body["plans"]}
    assert prices == {"free": 0.0, "premium": 99.0, "pro": 199.0}
    assert body["cashfree"]["environment"] == "sandbox"
    assert body["cashfree"]["configured"] is False

    alice_h = {"Authorization": f"Bearer {_make_token(str(uuid.uuid4()), 'unconf@studentos.test')}"}
    cr = client.post(
        "/api/v1/billing/subscriptions/create",
        headers=alice_h,
        json={"plan_code": "premium", "customer_phone": "9876543210"},
    )
    # Honest 503 when keys are absent — NEVER fakes a subscription
    assert cr.status_code == 503


def test_live_payments_blocked_without_explicit_allow_flag(client: TestClient):
    os.environ["CASHFREE_CLIENT_ID"] = "PROD_KEY_TEST"
    os.environ["CASHFREE_CLIENT_SECRET"] = "PROD_SEC_TEST"
    os.environ["CASHFREE_ENVIRONMENT"] = "production"
    os.environ["CASHFREE_ALLOW_LIVE"] = "false"
    get_settings.cache_clear()
    try:
        alice_h = {"Authorization": f"Bearer {_make_token(str(uuid.uuid4()), 'liveguard@studentos.test')}"}
        cr = client.post(
            "/api/v1/billing/subscriptions/create",
            headers=alice_h,
            json={"plan_code": "pro", "customer_phone": "9876543210"},
        )
        assert cr.status_code == 503
        assert "disabled for safety" in cr.json()["detail"].lower()
    finally:
        _disable_sandbox_keys()


def test_full_cashfree_subscription_lifecycle_and_entitlements(client: TestClient):
    _enable_sandbox_keys()
    try:
        alice_id = str(uuid.uuid4())
        bob_id = str(uuid.uuid4())
        admin_id = str(uuid.uuid4())
        alice_h = {"Authorization": f"Bearer {_make_token(alice_id, 'alice.billing@studentos.test', 'Alice Billing')}"}
        bob_h = {"Authorization": f"Bearer {_make_token(bob_id, 'bob.billing@studentos.test', 'Bob Billing')}"}
        admin_h = {"Authorization": f"Bearer {_make_token(admin_id, 'admin@studentos.test', 'Admin')}"}

        # 1. Start on Free plan: resume limit is 1 -> 1st succeeds, 2nd blocked with 402!
        assert client.post("/api/v1/resumes", headers=alice_h, json={"title": "Resume 1"}).status_code == 201
        blocked = client.post("/api/v1/resumes", headers=alice_h, json={"title": "Resume 2"})
        assert blocked.status_code == 402

        # 2. Create Cashfree Premium (₹99/mo) subscription using mocked Cashfree HTTP API
        mock_create_resp = {
            "subscription_session_id": "sub_session_sandbox_abc123",
            "cf_subscription_id": "cf_sub_99001",
            "subscription_status": "INITIALIZED",
        }
        with patch(
            "app.integrations.payments.cashfree.CashfreeAdapter.create_subscription",
            new=AsyncMock(return_value=mock_create_resp),
        ):
            cr = client.post(
                "/api/v1/billing/subscriptions/create",
                headers=alice_h,
                json={"plan_code": "premium", "customer_phone": "9876543210", "payment_methods": ["upi", "card"]},
            )
        assert cr.status_code == 201, cr.text
        sub_id = cr.json()["subscription_id"]
        assert cr.json()["subscription_session_id"] == "sub_session_sandbox_abc123"
        assert cr.json()["environment"] == "sandbox"

        # 3. CRITICAL: Before verified payment, plan MUST still be FREE!
        sub_state = client.get("/api/v1/billing/subscription", headers=alice_h).json()
        assert sub_state["active_plan"]["code"] == "free"
        assert sub_state["is_paid"] is False

        # Cross-user IDOR protection on verify & cancel
        assert client.post(f"/api/v1/billing/subscriptions/{sub_id}/verify", headers=bob_h).status_code == 404
        assert client.post(f"/api/v1/billing/subscriptions/{sub_id}/cancel", headers=bob_h, json={}).status_code == 404

        # 4. Webhook signature rejection tests (missing, invalid, stale timestamp)
        sample_payload = json.dumps({"type": "SUBSCRIPTION_PAYMENT_SUCCESS", "data": {}}).encode("utf-8")
        assert client.post("/api/v1/billing/webhooks/cashfree", content=sample_payload).status_code == 400
        bad_ts = str(int(time.time() * 1000))
        assert (
            client.post(
                "/api/v1/billing/webhooks/cashfree",
                content=sample_payload,
                headers={"x-webhook-signature": "bad_sig==", "x-webhook-timestamp": bad_ts},
            ).status_code
            == 400
        )
        stale_ms = int((time.time() - 900) * 1000)
        stale_sig, stale_ts = _sign_webhook(sample_payload, TEST_CF_SECRET, timestamp_ms=stale_ms)
        assert (
            client.post(
                "/api/v1/billing/webhooks/cashfree",
                content=sample_payload,
                headers={"x-webhook-signature": stale_sig, "x-webhook-timestamp": stale_ts},
            ).status_code
            == 400
        )

        # 5. Verified SUBSCRIPTION_PAYMENT_SUCCESS webhook activates Premium & generates invoice
        success_event = {
            "type": "SUBSCRIPTION_PAYMENT_SUCCESS",
            "data": {
                "subscription": {"subscription_id": sub_id, "subscription_status": "ACTIVE"},
                "payment": {
                    "cf_payment_id": "cf_pay_cycle1_001",
                    "payment_amount": 99.0,
                    "payment_group": "upi",
                    "payment_time": datetime.now(timezone.utc).isoformat(),
                },
            },
        }
        raw_success = json.dumps(success_event).encode("utf-8")
        sig1, ts1 = _sign_webhook(raw_success, TEST_CF_SECRET)
        wh1 = client.post(
            "/api/v1/billing/webhooks/cashfree",
            content=raw_success,
            headers={"x-webhook-signature": sig1, "x-webhook-timestamp": ts1},
        )
        assert wh1.status_code == 200 and wh1.json()["duplicate"] is False

        # Premium is now ACTIVE -> 2nd resume creation MUST succeed!
        active_state = client.get("/api/v1/billing/subscription", headers=alice_h).json()
        assert active_state["active_plan"]["code"] == "premium"
        assert active_state["is_paid"] is True
        first_period_end = active_state["subscription"]["current_period_end"]
        assert client.post("/api/v1/resumes", headers=alice_h, json={"title": "Resume 2 Premium"}).status_code == 201

        # 6. Duplicate webhook delivery MUST be idempotent (no duplicate tx, no double period extension)
        wh_dup = client.post(
            "/api/v1/billing/webhooks/cashfree",
            content=raw_success,
            headers={"x-webhook-signature": sig1, "x-webhook-timestamp": ts1},
        )
        assert wh_dup.status_code == 200 and wh_dup.json()["duplicate"] is True
        hist1 = client.get("/api/v1/billing/history", headers=alice_h).json()
        assert len(hist1["transactions"]) == 1
        assert hist1["transactions"][0]["invoice"]["invoice_number"].startswith("SOS-")
        assert (
            client.get("/api/v1/billing/subscription", headers=alice_h).json()["subscription"]["current_period_end"]
            == first_period_end
        )

        # 7. Recurring renewal webhook (cycle 2) extends period by 30 days & creates 2nd invoice
        renewal_event = {
            "type": "SUBSCRIPTION_PAYMENT_SUCCESS",
            "data": {
                "subscription": {"subscription_id": sub_id, "subscription_status": "ACTIVE"},
                "payment": {
                    "cf_payment_id": "cf_pay_cycle2_002",
                    "payment_amount": 99.0,
                    "payment_group": "upi",
                    "payment_time": datetime.now(timezone.utc).isoformat(),
                },
            },
        }
        raw_ren = json.dumps(renewal_event).encode("utf-8")
        sig_r, ts_r = _sign_webhook(raw_ren, TEST_CF_SECRET)
        assert (
            client.post(
                "/api/v1/billing/webhooks/cashfree",
                content=raw_ren,
                headers={"x-webhook-signature": sig_r, "x-webhook-timestamp": ts_r},
            ).status_code
            == 200
        )
        hist2 = client.get("/api/v1/billing/history", headers=alice_h).json()
        assert len(hist2["transactions"]) == 2
        renewed_end = client.get("/api/v1/billing/subscription", headers=alice_h).json()["subscription"]["current_period_end"]
        assert renewed_end > first_period_end

        # 8. Failed payment webhook marks past_due and logs failed transaction
        fail_event = {
            "type": "SUBSCRIPTION_PAYMENT_FAILED",
            "data": {
                "subscription": {"subscription_id": sub_id},
                "payment": {
                    "cf_payment_id": "cf_pay_cycle3_fail",
                    "payment_amount": 99.0,
                    "failure_reason": "Insufficient balance in UPI account",
                },
            },
        }
        raw_fail = json.dumps(fail_event).encode("utf-8")
        sig_f, ts_f = _sign_webhook(raw_fail, TEST_CF_SECRET)
        assert (
            client.post(
                "/api/v1/billing/webhooks/cashfree",
                content=raw_fail,
                headers={"x-webhook-signature": sig_f, "x-webhook-timestamp": ts_f},
            ).status_code
            == 200
        )
        assert client.get("/api/v1/billing/subscription", headers=alice_h).json()["status"] == "past_due"

        # 9. Admin billing overview RBAC check
        assert client.get("/api/v1/admin/billing/overview", headers=alice_h).status_code == 403
        adm = client.get("/api/v1/admin/billing/overview", headers=admin_h)
        assert adm.status_code == 200
        assert adm.json()["total_verified_revenue_inr"] == 198.0
        assert adm.json()["failed_payments_count"] == 1

        # 10. Cancel subscription via API (calls Cashfree /manage CANCEL)
        with patch(
            "app.integrations.payments.cashfree.CashfreeAdapter.cancel_subscription",
            new=AsyncMock(return_value={"subscription_status": "CANCELLED"}),
        ):
            cn = client.post(
                f"/api/v1/billing/subscriptions/{sub_id}/cancel",
                headers=alice_h,
                json={"reason": "Done with semester exams"},
            )
        assert cn.status_code == 200 and cn.json()["cancelled"] is True
        assert cn.json()["status"] == "cancelled"

        # 11. Expired subscription automatically downgrades entitlement back to FREE!
        factory = get_session_factory()
        with factory() as db:
            row = db.query(UserSubscription).filter(UserSubscription.subscription_id == sub_id).first()
            row.status = "active"
            row.current_period_end = datetime.now(timezone.utc) - timedelta(days=2)
            db.commit()

        exp_state = client.get("/api/v1/billing/subscription", headers=alice_h).json()
        assert exp_state["active_plan"]["code"] == "free"
        assert exp_state["status"] == "expired"

        # On Free plan again, trying to create a 3rd resume is blocked with 402
        assert client.post("/api/v1/resumes", headers=alice_h, json={"title": "Resume 3 Blocked"}).status_code == 402

    finally:
        _disable_sandbox_keys()


def test_server_side_verify_endpoint_does_not_activate_unpaid_initialized(client: TestClient):
    _enable_sandbox_keys()
    try:
        u_h = {"Authorization": f"Bearer {_make_token(str(uuid.uuid4()), 'verifycheck@studentos.test')}"}
        with patch(
            "app.integrations.payments.cashfree.CashfreeAdapter.create_subscription",
            new=AsyncMock(
                return_value={
                    "subscription_session_id": "sess_unpaid",
                    "cf_subscription_id": "cf_unpaid_1",
                    "subscription_status": "INITIALIZED",
                }
            ),
        ):
            sub_id = client.post(
                "/api/v1/billing/subscriptions/create",
                headers=u_h,
                json={"plan_code": "pro", "customer_phone": "9876543210"},
            ).json()["subscription_id"]

        with (
            patch(
                "app.integrations.payments.cashfree.CashfreeAdapter.fetch_subscription",
                new=AsyncMock(return_value={"subscription_status": "INITIALIZED", "cf_subscription_id": "cf_unpaid_1"}),
            ),
            patch(
                "app.integrations.payments.cashfree.CashfreeAdapter.fetch_subscription_payments",
                new=AsyncMock(return_value=[]),
            ),
        ):
            vr = client.post(f"/api/v1/billing/subscriptions/{sub_id}/verify", headers=u_h)
        assert vr.status_code == 200
        assert vr.json()["verified"] is False
        assert vr.json()["active_plan"]["code"] == "free"
    finally:
        _disable_sandbox_keys()
