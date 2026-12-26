from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.shared import new_uuid, utcnow


class SubscriptionPlan(Base):
    __tablename__ = "subscription_plans"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)  # free|premium|pro
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    price_inr: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="INR")
    billing_interval: Mapped[str] = mapped_column(String(16), nullable=False, default="month")
    description: Mapped[str] = mapped_column(Text, default="")
    features_json: Mapped[list[str]] = mapped_column(JSON, default=list)
    limits_json: Mapped[dict] = mapped_column(JSON, default=dict)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class UserSubscription(Base):
    __tablename__ = "user_subscriptions"
    __table_args__ = (Index("ix_user_subs_user_status", "user_id", "status"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    plan_code: Mapped[str] = mapped_column(String(32), nullable=False, default="free", index=True)
    subscription_id: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    cf_subscription_id: Mapped[str | None] = mapped_column(String(120), index=True)
    cf_session_id: Mapped[str | None] = mapped_column(String(255))
    # created|initialized|bank_approval_pending|active|on_hold|past_due|cancelled|expired|failed|completed
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="created", index=True)
    environment: Mapped[str] = mapped_column(String(20), nullable=False, default="sandbox")
    payment_method_type: Mapped[str | None] = mapped_column(String(48))  # upi|card|enach|pnach
    amount_inr: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="INR")
    current_period_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    current_period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_charge_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_reason: Mapped[str | None] = mapped_column(Text)
    failure_reason: Mapped[str | None] = mapped_column(Text)
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    transactions: Mapped[list[PaymentTransaction]] = relationship(
        back_populates="subscription", cascade="all, delete-orphan"
    )


class PaymentTransaction(Base):
    __tablename__ = "payment_transactions"
    __table_args__ = (Index("ix_pay_tx_user_created", "user_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    subscription_record_id: Mapped[str | None] = mapped_column(
        ForeignKey("user_subscriptions.id", ondelete="SET NULL"), index=True
    )
    merchant_subscription_id: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    cf_subscription_id: Mapped[str | None] = mapped_column(String(120))
    cf_payment_id: Mapped[str | None] = mapped_column(String(120), unique=True, index=True)
    amount_inr: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="INR")
    payment_method: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")  # pending|success|failed|cancelled|refunded
    billing_cycle_number: Mapped[int] = mapped_column(Integer, default=1)
    raw_event_type: Mapped[str | None] = mapped_column(String(80))
    failure_reason: Mapped[str | None] = mapped_column(Text)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    subscription: Mapped[UserSubscription | None] = relationship(back_populates="transactions")


class BillingInvoice(Base):
    __tablename__ = "billing_invoices"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    invoice_number: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    transaction_id: Mapped[str | None] = mapped_column(
        ForeignKey("payment_transactions.id", ondelete="SET NULL"), unique=True
    )
    plan_code: Mapped[str] = mapped_column(String(32), nullable=False)
    amount_inr: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="INR")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="paid")
    notes: Mapped[str | None] = mapped_column(Text)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class WebhookEvent(Base):
    """Stores Cashfree webhook deliveries for strict idempotency & auditability."""
    __tablename__ = "webhook_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    event_id: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    provider: Mapped[str] = mapped_column(String(32), nullable=False, default="cashfree")
    event_type: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    signature_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    subscription_id: Mapped[str | None] = mapped_column(String(120), index=True)
    cf_payment_id: Mapped[str | None] = mapped_column(String(120))
    payload_json: Mapped[dict] = mapped_column(JSON, default=dict)
    processing_status: Mapped[str] = mapped_column(String(32), default="processed")
    error_message: Mapped[str | None] = mapped_column(Text)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
