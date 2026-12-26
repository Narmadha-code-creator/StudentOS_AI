from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import AuthenticatedUser, check_rate_limit, get_current_user, require_admin
from app.integrations.ai.adapter import IntegrationNotConfiguredError
from app.integrations.payments.cashfree import (
    CashfreeAPIError,
    cashfree_adapter,
    compute_webhook_event_id,
)
from app.models.billing import (
    BillingInvoice,
    PaymentTransaction,
    SubscriptionPlan,
    UserSubscription,
    WebhookEvent,
)
from app.models.shared import AuditLog, Notification
from app.services.activity import ensure_student_profile
from app.services.entitlements import (
    get_effective_subscription,
    get_plan_definition,
    get_usage_summary,
    seed_subscription_plans,
)

router = APIRouter(tags=["Billing & Cashfree Subscriptions"])


class CreateSubscriptionRequest(BaseModel):
    plan_code: str = Field(..., pattern="^(premium|pro)$")
    customer_phone: str = Field(..., min_length=10, max_length=15, pattern=r"^\+?[0-9]{10,14}$")
    payment_methods: Optional[list[str]] = None  # defaults to ['upi', 'card', 'enach']


class CancelSubscriptionRequest(BaseModel):
    reason: Optional[str] = Field(default="Cancelled by student", max_length=500)


def _serialize_subscription(sub: UserSubscription | None, effective_plan: dict[str, Any]) -> dict[str, Any]:
    if sub is None:
        return {
            "active_plan": effective_plan,
            "subscription": None,
            "status": "free",
            "is_paid": False,
        }
    return {
        "active_plan": effective_plan,
        "is_paid": effective_plan["code"] in ("premium", "pro"),
        "status": sub.status,
        "subscription": {
            "id": sub.id,
            "subscription_id": sub.subscription_id,
            "cf_subscription_id": sub.cf_subscription_id,
            "plan_code": sub.plan_code,
            "status": sub.status,
            "environment": sub.environment,
            "payment_method_type": sub.payment_method_type,
            "amount_inr": sub.amount_inr,
            "currency": sub.currency,
            "current_period_start": sub.current_period_start.isoformat() if sub.current_period_start else None,
            "current_period_end": sub.current_period_end.isoformat() if sub.current_period_end else None,
            "next_charge_at": sub.next_charge_at.isoformat() if sub.next_charge_at else None,
            "cancelled_at": sub.cancelled_at.isoformat() if sub.cancelled_at else None,
            "cancel_reason": sub.cancel_reason,
            "failure_reason": sub.failure_reason,
            "last_verified_at": sub.last_verified_at.isoformat() if sub.last_verified_at else None,
            "created_at": sub.created_at.isoformat() if sub.created_at else None,
        },
    }


def _issue_invoice_if_missing(db: Session, tx: PaymentTransaction, plan_code: str) -> BillingInvoice | None:
    existing = db.query(BillingInvoice).filter(BillingInvoice.transaction_id == tx.id).first()
    if existing:
        return existing
    inv_num = f"SOS-{datetime.now(timezone.utc).strftime('%Y%m')}-{uuid.uuid4().hex[:8].upper()}"
    inv = BillingInvoice(
        invoice_number=inv_num,
        user_id=tx.user_id,
        transaction_id=tx.id,
        plan_code=plan_code,
        amount_inr=tx.amount_inr,
        currency=tx.currency,
        status="paid",
        notes="Monthly StudentOS AI subscription receipt (applicable GST included/managed as per merchant invoice settings).",
    )
    db.add(inv)
    db.flush()
    return inv


def _extend_billing_period(sub: UserSubscription, paid_at: datetime) -> None:
    now = paid_at if paid_at.tzinfo else paid_at.replace(tzinfo=timezone.utc)
    if sub.current_period_end:
        curr_end = sub.current_period_end if sub.current_period_end.tzinfo else sub.current_period_end.replace(tzinfo=timezone.utc)
        base = max(curr_end, now)
    else:
        base = now
        sub.current_period_start = now
    next_end = base + timedelta(days=30)
    sub.current_period_end = next_end
    sub.next_charge_at = next_end
    sub.status = "active"
    sub.failure_reason = None


def _record_verified_payment(
    db: Session,
    sub: UserSubscription,
    *,
    cf_payment_id: str | None,
    amount_inr: float,
    payment_method: str | None,
    event_type: str,
    paid_at: datetime | None = None,
) -> tuple[PaymentTransaction, bool]:
    """
    Idempotently records a verified successful payment and activates/renews the subscription.
    Returns (transaction, is_new_record).
    """
    if cf_payment_id:
        existing = db.query(PaymentTransaction).filter(PaymentTransaction.cf_payment_id == cf_payment_id).first()
        if existing:
            return existing, False

    ts = paid_at or datetime.now(timezone.utc)
    existing_count = (
        db.query(func.count(PaymentTransaction.id))
        .filter(
            PaymentTransaction.merchant_subscription_id == sub.subscription_id,
            PaymentTransaction.status == "success",
        )
        .scalar()
        or 0
    )
    tx = PaymentTransaction(
        user_id=sub.user_id,
        subscription_record_id=sub.id,
        merchant_subscription_id=sub.subscription_id,
        cf_subscription_id=sub.cf_subscription_id,
        cf_payment_id=cf_payment_id or f"cf_pay_{uuid.uuid4().hex[:12]}",
        amount_inr=amount_inr or sub.amount_inr,
        currency="INR",
        payment_method=payment_method or sub.payment_method_type,
        status="success",
        billing_cycle_number=existing_count + 1,
        raw_event_type=event_type,
        paid_at=ts,
    )
    db.add(tx)
    db.flush()

    if payment_method:
        sub.payment_method_type = payment_method
    sub.last_verified_at = datetime.now(timezone.utc)
    _extend_billing_period(sub, ts)
    _issue_invoice_if_missing(db, tx, sub.plan_code)

    db.add(
        Notification(
            user_id=sub.user_id,
            title=f"Subscription Active: {sub.plan_code.title()} Plan",
            message=(
                f"Payment of ₹{tx.amount_inr:.0f} verified! Your {sub.plan_code.title()} plan is active "
                f"until {sub.current_period_end.strftime('%d %b %Y') if sub.current_period_end else 'next cycle'}."
            ),
            category="billing",
            link="/subscription",
        )
    )
    return tx, True


@router.get("/billing/plans")
def list_billing_plans(db: Session = Depends(get_db)):
    seed_subscription_plans(db)
    rows = db.query(SubscriptionPlan).filter(SubscriptionPlan.is_active.is_(True)).order_by(SubscriptionPlan.sort_order).all()
    return {
        "cashfree": cashfree_adapter.status(),
        "plans": [
            {
                "code": p.code,
                "name": p.name,
                "price_inr": p.price_inr,
                "currency": p.currency,
                "billing_interval": p.billing_interval,
                "description": p.description,
                "features": p.features_json or [],
                "limits": p.limits_json or {},
            }
            for p in rows
        ],
    }


@router.get("/billing/subscription")
def get_my_subscription(
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    seed_subscription_plans(db)
    ensure_student_profile(db, user)
    sub, effective_plan = get_effective_subscription(db, user.id)
    # Also surface the latest pending/failed/expired subscription if no active one exists
    latest_record = sub or (
        db.query(UserSubscription)
        .filter(UserSubscription.user_id == user.id)
        .order_by(UserSubscription.created_at.desc())
        .first()
    )
    result = _serialize_subscription(latest_record, effective_plan)
    result["usage"] = get_usage_summary(db, user.id)
    result["cashfree"] = cashfree_adapter.status()
    return result


@router.post("/billing/subscriptions/create", status_code=status.HTTP_201_CREATED)
async def create_subscription(
    payload: CreateSubscriptionRequest,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Creates a real Cashfree recurring monthly subscription mandate (UPI AutoPay / Card / eNACH).
    IMPORTANT: Does NOT activate the paid plan yet! Activation happens ONLY after verified
    webhook payment confirmation or server-side verification against Cashfree APIs.
    """
    check_rate_limit(request, scope="billing_create", limit_per_minute=10)
    seed_subscription_plans(db)
    profile = ensure_student_profile(db, user)

    plan = get_plan_definition(db, payload.plan_code)
    if plan["price_inr"] <= 0:
        raise HTTPException(status_code=400, detail="Free plan does not require a payment mandate.")

    if not cashfree_adapter.is_configured:
        raise HTTPException(
            status_code=503,
            detail=(
                "Cashfree Subscriptions is not configured yet. Set CASHFREE_CLIENT_ID and "
                "CASHFREE_CLIENT_SECRET (Sandbox keys first) in backend/.env. No fake payment was created."
            ),
        )

    merchant_sub_id = f"sos_{payload.plan_code}_{uuid.uuid4().hex[:14]}"
    allowed_methods = {"upi", "card", "enach", "pnach"}
    methods = [m.lower() for m in (payload.payment_methods or ["upi", "card", "enach"]) if m.lower() in allowed_methods]
    if not methods:
        methods = ["upi", "card"]

    return_url = cashfree_adapter.settings.cashfree_return_url.replace("{subscription_id}", merchant_sub_id)
    phone = payload.customer_phone.strip().lstrip("+")
    if len(phone) == 12 and phone.startswith("91"):
        phone = phone[2:]

    try:
        cf_resp = await cashfree_adapter.create_subscription(
            subscription_id=merchant_sub_id,
            customer_name=profile.full_name or user.full_name or "Student",
            customer_email=profile.email or user.email,
            customer_phone=phone,
            plan_name=f"StudentOS {plan['name']} Monthly",
            plan_amount_inr=plan["price_inr"],
            plan_max_amount_inr=plan["price_inr"],
            return_url=return_url,
            plan_note=f"StudentOS AI {plan['name']} Plan — ₹{plan['price_inr']:.0f}/month",
            payment_methods=methods,
        )
    except IntegrationNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except CashfreeAPIError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    session_id = cf_resp.get("subscription_session_id")
    cf_sub_id = str(cf_resp.get("cf_subscription_id") or "")
    cf_status = str(cf_resp.get("subscription_status") or "INITIALIZED").lower()

    sub = UserSubscription(
        user_id=user.id,
        plan_code=payload.plan_code,
        subscription_id=merchant_sub_id,
        cf_subscription_id=cf_sub_id or None,
        cf_session_id=session_id,
        status=cf_status if cf_status in ("initialized", "bank_approval_pending") else "initialized",
        environment=cashfree_adapter.environment,
        amount_inr=plan["price_inr"],
        currency="INR",
    )
    db.add(sub)
    db.add(
        AuditLog(
            actor_id=user.id,
            action="subscription_created",
            target_type="subscription",
            target_id=merchant_sub_id,
            details={"plan_code": payload.plan_code, "environment": cashfree_adapter.environment},
        )
    )
    db.commit()
    db.refresh(sub)

    return {
        "subscription_id": merchant_sub_id,
        "cf_subscription_id": cf_sub_id or None,
        "subscription_session_id": session_id,
        "environment": cashfree_adapter.environment,
        "plan_code": payload.plan_code,
        "amount_inr": plan["price_inr"],
        "status": sub.status,
        "payment_methods": methods,
    }


@router.post("/billing/subscriptions/{subscription_id}/verify")
async def verify_subscription(
    subscription_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Authoritatively verifies a subscription against Cashfree's server APIs.
    Activates the plan ONLY if a verified successful payment is confirmed by Cashfree.
    """
    sub = (
        db.query(UserSubscription)
        .filter(UserSubscription.subscription_id == subscription_id, UserSubscription.user_id == user.id)
        .first()
    )
    if not sub:
        raise HTTPException(status_code=404, detail="Subscription not found.")

    if not cashfree_adapter.is_configured:
        raise HTTPException(
            status_code=503,
            detail="Cashfree credentials are not configured on the backend to verify this subscription.",
        )

    try:
        cf_sub = await cashfree_adapter.fetch_subscription(subscription_id)
        cf_payments = await cashfree_adapter.fetch_subscription_payments(subscription_id)
    except IntegrationNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except CashfreeAPIError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    cf_status = str(cf_sub.get("subscription_status") or "").upper()
    if cf_sub.get("cf_subscription_id"):
        sub.cf_subscription_id = str(cf_sub["cf_subscription_id"])
    sub.last_verified_at = datetime.now(timezone.utc)

    # Check authoritative payments list for verified SUCCESS payments
    verified_payment_found = False
    for p in cf_payments:
        p_status = str(p.get("payment_status") or "").upper()
        if p_status == "SUCCESS":
            verified_payment_found = True
            paid_at_raw = p.get("payment_time") or p.get("payment_completion_time")
            paid_at = _parse_iso(paid_at_raw)
            _record_verified_payment(
                db,
                sub,
                cf_payment_id=str(p.get("cf_payment_id") or p.get("payment_id") or ""),
                amount_inr=float(p.get("payment_amount") or sub.amount_inr),
                payment_method=str(p.get("payment_group") or sub.payment_method_type or ""),
                event_type="SERVER_VERIFY_SUCCESS",
                paid_at=paid_at,
            )

    if not verified_payment_found:
        if cf_status in ("CANCELLED", "CUSTOMER_CANCELLED"):
            sub.status = "cancelled"
            sub.cancelled_at = sub.cancelled_at or datetime.now(timezone.utc)
        elif cf_status == "EXPIRED":
            sub.status = "expired"
        elif cf_status in ("FAILED", "BANK_APPROVAL_FAILED"):
            sub.status = "failed"
        elif cf_status == "ON_HOLD":
            sub.status = "on_hold"
        elif cf_status == "BANK_APPROVAL_PENDING":
            sub.status = "bank_approval_pending"
        # NOTE: Even if cf_status == "INITIALIZED", we DO NOT activate paid access until a payment succeeds!

    db.commit()
    db.refresh(sub)
    _, eff_plan = get_effective_subscription(db, user.id)
    return {
        "verified": verified_payment_found,
        "cashfree_status": cf_status,
        **_serialize_subscription(sub, eff_plan),
    }


@router.post("/billing/subscriptions/{subscription_id}/cancel")
async def cancel_subscription(
    subscription_id: str,
    payload: CancelSubscriptionRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sub = (
        db.query(UserSubscription)
        .filter(UserSubscription.subscription_id == subscription_id, UserSubscription.user_id == user.id)
        .first()
    )
    if not sub:
        raise HTTPException(status_code=404, detail="Subscription not found.")
    if sub.status in ("cancelled", "expired"):
        return {"cancelled": True, "status": sub.status, "message": "Subscription is already stopped."}

    if cashfree_adapter.is_configured:
        try:
            await cashfree_adapter.cancel_subscription(subscription_id)
        except CashfreeAPIError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
    else:
        raise HTTPException(
            status_code=503,
            detail="Cashfree credentials are not configured; cannot revoke mandate with Cashfree.",
        )

    sub.status = "cancelled"
    sub.cancelled_at = datetime.now(timezone.utc)
    sub.cancel_reason = payload.reason
    sub.next_charge_at = None
    db.add(
        AuditLog(
            actor_id=user.id,
            action="subscription_cancelled",
            target_type="subscription",
            target_id=subscription_id,
            details={"reason": payload.reason},
        )
    )
    db.add(
        Notification(
            user_id=user.id,
            title="Subscription Cancelled",
            message=(
                f"Your {sub.plan_code.title()} subscription auto-renewal has been cancelled. "
                + (
                    f"Access remains active until {sub.current_period_end.strftime('%d %b %Y')}."
                    if sub.current_period_end and _to_utc(sub.current_period_end) > datetime.now(timezone.utc)
                    else "Your account is now on the Free plan."
                )
            ),
            category="billing",
            link="/subscription",
        )
    )
    db.commit()
    return {
        "cancelled": True,
        "status": sub.status,
        "access_until": sub.current_period_end.isoformat() if sub.current_period_end else None,
    }


@router.get("/billing/history")
def get_billing_history(
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    txs = (
        db.query(PaymentTransaction)
        .filter(PaymentTransaction.user_id == user.id)
        .order_by(PaymentTransaction.created_at.desc())
        .limit(50)
        .all()
    )
    invoices = {
        inv.transaction_id: inv
        for inv in db.query(BillingInvoice).filter(BillingInvoice.user_id == user.id).all()
    }
    return {
        "transactions": [
            {
                "id": t.id,
                "subscription_id": t.merchant_subscription_id,
                "cf_payment_id": t.cf_payment_id,
                "amount_inr": t.amount_inr,
                "currency": t.currency,
                "payment_method": t.payment_method,
                "status": t.status,
                "billing_cycle_number": t.billing_cycle_number,
                "failure_reason": t.failure_reason,
                "paid_at": t.paid_at.isoformat() if t.paid_at else None,
                "created_at": t.created_at.isoformat() if t.created_at else None,
                "invoice": (
                    {
                        "invoice_number": invoices[t.id].invoice_number,
                        "plan_code": invoices[t.id].plan_code,
                        "issued_at": invoices[t.id].issued_at.isoformat() if invoices[t.id].issued_at else None,
                    }
                    if t.id in invoices
                    else None
                ),
            }
            for t in txs
        ]
    }


@router.post("/billing/webhooks/cashfree")
async def cashfree_webhook(request: Request, db: Session = Depends(get_db)):
    """
    Official Cashfree Subscriptions Webhook Receiver.
    - Verifies HMAC-SHA256 signature against EXACT raw request bytes (never re-serialized JSON).
    - Rejects missing/invalid signatures and stale timestamps with HTTP 400.
    - Strictly idempotent via unique WebhookEvent.event_id & PaymentTransaction.cf_payment_id.
    """
    raw_body = await request.body()
    signature = request.headers.get("x-webhook-signature")
    timestamp = request.headers.get("x-webhook-timestamp")

    ok, reason = cashfree_adapter.verify_webhook_signature(raw_body, signature, timestamp)
    if not ok:
        raise HTTPException(status_code=400, detail=f"Webhook verification failed: {reason}")

    try:
        payload = await request.json()
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid JSON webhook body.") from exc

    event_type = str(payload.get("type") or payload.get("event_type") or "UNKNOWN").upper()
    data = payload.get("data") or {}
    sub_data = data.get("subscription") or data.get("subscription_details") or {}
    pay_data = data.get("payment") or data.get("payment_details") or {}

    merchant_sub_id = str(
        sub_data.get("subscription_id")
        or data.get("subscription_id")
        or pay_data.get("subscription_id")
        or ""
    )
    cf_payment_id = str(pay_data.get("cf_payment_id") or pay_data.get("payment_id") or "")

    event_id = compute_webhook_event_id(timestamp or "", event_type, merchant_sub_id, cf_payment_id, raw_body)
    if db.query(WebhookEvent).filter(WebhookEvent.event_id == event_id).first():
        return {"status": "ok", "duplicate": True, "event_type": event_type}

    ev = WebhookEvent(
        event_id=event_id,
        provider="cashfree",
        event_type=event_type,
        signature_verified=True,
        subscription_id=merchant_sub_id or None,
        cf_payment_id=cf_payment_id or None,
        payload_json=payload,
        processing_status="processing",
    )
    db.add(ev)
    db.flush()

    sub = (
        db.query(UserSubscription).filter(UserSubscription.subscription_id == merchant_sub_id).first()
        if merchant_sub_id
        else None
    )

    try:
        if sub is None:
            ev.processing_status = "ignored"
            ev.error_message = f"No local subscription matching '{merchant_sub_id}'."
        elif event_type in ("SUBSCRIPTION_PAYMENT_SUCCESS",):
            amt = float(pay_data.get("payment_amount") or sub.amount_inr)
            method = str(pay_data.get("payment_group") or pay_data.get("payment_method") or sub.payment_method_type or "")
            paid_at = _parse_iso(pay_data.get("payment_time") or pay_data.get("payment_completion_time"))
            _record_verified_payment(
                db,
                sub,
                cf_payment_id=cf_payment_id or None,
                amount_inr=amt,
                payment_method=method or None,
                event_type=event_type,
                paid_at=paid_at,
            )
            ev.processing_status = "processed"
        elif event_type == "SUBSCRIPTION_PAYMENT_FAILED":
            reason_msg = str(pay_data.get("failure_reason") or pay_data.get("error_description") or "Payment failed")
            if not (cf_payment_id and db.query(PaymentTransaction).filter(PaymentTransaction.cf_payment_id == cf_payment_id).first()):
                db.add(
                    PaymentTransaction(
                        user_id=sub.user_id,
                        subscription_record_id=sub.id,
                        merchant_subscription_id=sub.subscription_id,
                        cf_subscription_id=sub.cf_subscription_id,
                        cf_payment_id=cf_payment_id or None,
                        amount_inr=float(pay_data.get("payment_amount") or sub.amount_inr),
                        currency="INR",
                        payment_method=str(pay_data.get("payment_group") or ""),
                        status="failed",
                        raw_event_type=event_type,
                        failure_reason=reason_msg,
                    )
                )
            # Do NOT upgrade unpaid users; mark previously active subscriptions as past_due
            sub.status = "past_due" if sub.current_period_end else "failed"
            sub.failure_reason = reason_msg
            db.add(
                Notification(
                    user_id=sub.user_id,
                    title="Subscription Payment Failed",
                    message=f"Your recurring payment for {sub.plan_code.title()} failed: {reason_msg}",
                    category="billing",
                    link="/subscription",
                )
            )
            ev.processing_status = "processed"
        elif event_type == "SUBSCRIPTION_PAYMENT_CANCELLED":
            if cf_payment_id and not db.query(PaymentTransaction).filter(PaymentTransaction.cf_payment_id == cf_payment_id).first():
                db.add(
                    PaymentTransaction(
                        user_id=sub.user_id,
                        subscription_record_id=sub.id,
                        merchant_subscription_id=sub.subscription_id,
                        cf_payment_id=cf_payment_id,
                        amount_inr=float(pay_data.get("payment_amount") or sub.amount_inr),
                        currency="INR",
                        status="cancelled",
                        raw_event_type=event_type,
                    )
                )
            ev.processing_status = "processed"
        elif event_type in ("SUBSCRIPTION_STATUS_CHANGED", "SUBSCRIPTION_AUTH_STATUS"):
            new_status = str(sub_data.get("subscription_status") or data.get("status") or "").upper()
            if new_status in ("CANCELLED", "CUSTOMER_CANCELLED"):
                sub.status = "cancelled"
                sub.cancelled_at = sub.cancelled_at or datetime.now(timezone.utc)
                sub.next_charge_at = None
            elif new_status == "EXPIRED":
                sub.status = "expired"
                sub.next_charge_at = None
            elif new_status == "COMPLETED":
                sub.status = "completed"
                sub.next_charge_at = None
            elif new_status == "ON_HOLD":
                sub.status = "on_hold"
            elif new_status == "BANK_APPROVAL_PENDING":
                sub.status = "bank_approval_pending"
            elif new_status == "ACTIVE":
                # Mandate authorized — do NOT grant paid period unless a payment has actually succeeded
                has_success_tx = (
                    db.query(PaymentTransaction)
                    .filter(
                        PaymentTransaction.merchant_subscription_id == sub.subscription_id,
                        PaymentTransaction.status == "success",
                    )
                    .first()
                    is not None
                )
                if has_success_tx:
                    sub.status = "active"
                else:
                    sub.status = "initialized"
            sub.last_verified_at = datetime.now(timezone.utc)
            ev.processing_status = "processed"
        elif event_type == "SUBSCRIPTION_REFUND_STATUS":
            if cf_payment_id:
                tx = db.query(PaymentTransaction).filter(PaymentTransaction.cf_payment_id == cf_payment_id).first()
                if tx:
                    tx.status = "refunded"
            ev.processing_status = "processed"
        else:
            ev.processing_status = "ignored"

        ev.processed_at = datetime.now(timezone.utc)
        db.commit()
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Webhook processing failed: {exc}") from exc

    return {"status": "ok", "duplicate": False, "event_type": event_type, "processing_status": ev.processing_status}


@router.get("/admin/billing/overview")
def admin_billing_overview(
    _admin: AuthenticatedUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    active_subs = db.query(UserSubscription).filter(UserSubscription.status == "active").all()
    active_paid = [s for s in active_subs if s.current_period_end is None or _to_utc(s.current_period_end) > now]
    total_revenue = (
        db.query(func.coalesce(func.sum(PaymentTransaction.amount_inr), 0.0))
        .filter(PaymentTransaction.status == "success")
        .scalar()
        or 0.0
    )
    failed_count = db.query(func.count(PaymentTransaction.id)).filter(PaymentTransaction.status == "failed").scalar() or 0
    webhooks_count = db.query(func.count(WebhookEvent.id)).scalar() or 0
    return {
        "active_paid_subscriptions": len(active_paid),
        "mrr_inr": round(sum(s.amount_inr for s in active_paid), 2),
        "total_verified_revenue_inr": round(float(total_revenue), 2),
        "failed_payments_count": failed_count,
        "webhooks_received_count": webhooks_count,
        "cashfree": cashfree_adapter.status(),
    }


def _to_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _parse_iso(val: Any) -> datetime | None:
    if not val or not isinstance(val, str):
        return None
    try:
        parsed = datetime.fromisoformat(val.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except ValueError:
        return None
