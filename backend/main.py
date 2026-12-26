"""RoomMate – Smart Food & Expense Tracker (backend API).

Run:  uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}
Docs: http://localhost:8000/docs

Base path for the API is /api; errors are {"detail": "..."}.
Auth is a Bearer JWT from POST /api/auth/register or /api/auth/login.
"""
import hashlib
import hmac
import logging
import os
import secrets
import urllib.parse
import urllib.request
import json as _json
import re
import secrets
import string
import time
from collections import defaultdict, deque
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from datetime import date, datetime, timedelta, timezone
from typing import List, Optional

import bcrypt
import jwt
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from database import get_db, init_db
from models import (
    Contribution,
    CookingSchedule,
    Expense,
    ExpenseCategory,
    MonthlyBudget,
    MonthlyMemberSnapshot,
    NotificationRead,
    ShoppingItem,
    AppSetting,
    EmailOtp,
    Notification,
    PushSubscription,
    Room,
    RoomMember,
    User,
)

load_dotenv()
logger = logging.getLogger("roommate")

# --------------------------------------------------------------------------
# Config
# --------------------------------------------------------------------------
_DEV_SECRET = "dev-only-change-me-in-production"
JWT_SECRET = os.getenv("JWT_SECRET", _DEV_SECRET)
JWT_ALGORITHM = "HS256"
JWT_EXPIRY_DAYS = int(os.getenv("JWT_EXPIRY_DAYS", "30"))
_ENV = os.getenv("ENVIRONMENT", os.getenv("ENV", "development")).lower()
if JWT_SECRET == _DEV_SECRET:
    if _ENV in ("production", "prod"):
        raise RuntimeError(
            "JWT_SECRET must be set to a strong random value in production."
        )
    logger.warning(
        "JWT_SECRET is using the insecure dev default. "
        "Set JWT_SECRET in .env before deploying."
    )

CORS_ORIGINS = [
    o.strip()
    for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")
    if o.strip()
]

PAYMENT_METHODS = ("Cash", "UPI", "Bank Transfer")
PAYMENT_SOURCES = ("Room Fund", "Personal")
IST = timezone(timedelta(hours=5, minutes=30))


def now_ist() -> datetime:
    return datetime.now(IST)


def today_ist() -> date:
    return now_ist().date()
MEALS = ("breakfast", "lunch", "dinner")
LOW_BALANCE_THRESHOLD = 1000

app = FastAPI(title="RoomMate API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def _startup():
    init_db()


# Also init at import time so `uvicorn main:app` and tests that import the
# app without firing startup events still have tables + seeded categories.
init_db()


# --------------------------------------------------------------------------
# Passwords + JWT
# --------------------------------------------------------------------------
def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def create_token(user: User) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user.id),
        "email": user.email,
        "iat": now,
        "exp": now + timedelta(days=JWT_EXPIRY_DAYS),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Not authenticated")
    token = header[len("Bearer "):].strip()
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        user_id = int(payload.get("sub"))
    except (jwt.PyJWTError, TypeError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    return user


# Simple in-memory rate limiting (per process; enough for a single
# Render instance). Keyed by (bucket, client IP).
_RATE_BUCKETS = defaultdict(deque)


def rate_limit(request: Request, bucket: str, limit: int, window_secs: int = 300):
    ip = request.client.host if request.client else "unknown"
    now = time.monotonic()
    q = _RATE_BUCKETS[(bucket, ip)]
    while q and q[0] <= now - window_secs:
        q.popleft()
    if len(q) >= limit:
        raise HTTPException(status_code=429,
                            detail="Too many attempts. Wait a few minutes and try again.")
    q.append(now)


# --------------------------------------------------------------------------
# Request schemas
# --------------------------------------------------------------------------
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _validate_email(v: str) -> str:
    v = v.strip().lower()
    if not _EMAIL_RE.match(v):
        raise ValueError("Invalid email address")
    return v


class SendOtpIn(BaseModel):
    email: str

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        return _validate_email(v)


class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str
    password: str = Field(min_length=8, max_length=72)
    phone: Optional[str] = Field(default=None, max_length=20)
    otp: str = Field(min_length=6, max_length=6)

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        return _validate_email(v)

    @field_validator("otp")
    @classmethod
    def _otp(cls, v: str) -> str:
        v = v.strip()
        if len(v) != 6 or not v.isdigit():
            raise ValueError("Enter the 6-digit code sent to your email")
        return v

    @field_validator("password")
    @classmethod
    def _password(cls, v: str) -> str:
        if len(v.encode("utf-8")) > 72:  # bcrypt limit
            raise ValueError("Password is too long")
        if not any(c.isalpha() for c in v) or not any(c.isdigit() for c in v):
            raise ValueError("Password must contain letters and numbers")
        return v

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Name is required")
        return v


class PushSubIn(BaseModel):
    endpoint: str = Field(min_length=10, max_length=500)
    keys: dict

    @field_validator("endpoint")
    @classmethod
    def _endpoint(cls, v: str) -> str:
        if not v.startswith("https://"):
            raise ValueError("endpoint must be an https URL")
        return v

    @field_validator("keys")
    @classmethod
    def _keys(cls, v: dict) -> dict:
        for k in ("p256dh", "auth"):
            if not isinstance(v.get(k), str) or not (10 <= len(v[k]) <= 255):
                raise ValueError(f"keys.{k} is invalid")
        return v


class AiChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=1000)


class AiExpenseIn(BaseModel):
    text: str = Field(min_length=1, max_length=500)


class GoogleIn(BaseModel):
    credential: str = Field(min_length=10, max_length=4096)


class LoginIn(BaseModel):
    email: str
    password: str

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        return v.strip().lower()


class RoomCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    default_contribution: float = Field(default=0, ge=0, le=1000000)


class RoomJoinIn(BaseModel):
    invite_code: str = Field(min_length=1, max_length=16)


class RoomPatchIn(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    default_contribution: Optional[float] = Field(default=None, ge=0, le=1000000)


class AddMemberIn(BaseModel):
    email: str

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        return v.strip().lower()


class MemberPatchIn(BaseModel):
    # Explicit null resets the override back to the room default.
    monthly_contribution: Optional[float] = Field(default=None, ge=0, le=1000000)


class ContributionIn(BaseModel):
    member_user_id: Optional[int] = None
    amount: float = Field(gt=0, le=1000000)
    date: date
    method: str = "Cash"
    reference: Optional[str] = Field(default=None, max_length=120)
    notes: Optional[str] = Field(default=None, max_length=1000)

    @field_validator("method")
    @classmethod
    def _method(cls, v: str) -> str:
        if v not in PAYMENT_METHODS:
            raise ValueError(f"method must be one of {', '.join(PAYMENT_METHODS)}")
        return v


class ContributionPatchIn(BaseModel):
    member_user_id: Optional[int] = None
    amount: Optional[float] = Field(default=None, gt=0, le=1000000)
    date: Optional[date] = None
    method: Optional[str] = None
    reference: Optional[str] = Field(default=None, max_length=120)
    notes: Optional[str] = Field(default=None, max_length=1000)

    @field_validator("method")
    @classmethod
    def _method(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in PAYMENT_METHODS:
            raise ValueError(f"method must be one of {', '.join(PAYMENT_METHODS)}")
        return v


class ExpenseIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    amount: float = Field(gt=0, le=1000000)
    category: str = Field(min_length=1, max_length=80)
    date: date
    purchased_by: Optional[int] = None
    payment_source: Optional[str] = Field(default="Room Fund", max_length=60)
    description: Optional[str] = Field(default=None, max_length=1000)
    bill_image_url: Optional[str] = Field(default=None, max_length=500)

    @field_validator("payment_source")
    @classmethod
    def _source(cls, v):
        return _validate_payment_source(v) or "Room Fund"


class ExpensePatchIn(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    amount: Optional[float] = Field(default=None, gt=0, le=1000000)
    category: Optional[str] = Field(default=None, min_length=1, max_length=80)
    date: Optional[date] = None
    purchased_by: Optional[int] = None
    payment_source: Optional[str] = Field(default=None, max_length=60)
    description: Optional[str] = Field(default=None, max_length=1000)
    bill_image_url: Optional[str] = Field(default=None, max_length=500)

    @field_validator("payment_source")
    @classmethod
    def _source(cls, v):
        return _validate_payment_source(v)


def _validate_payment_source(v):
    if v is None:
        return v
    canon = {s.lower(): s for s in PAYMENT_SOURCES}.get(str(v).strip().lower())
    if not canon:
        raise ValueError("payment_source must be 'Room Fund' or 'Personal'")
    return canon


class ShoppingItemIn(BaseModel):
    item: str = Field(min_length=1, max_length=200)
    quantity: Optional[str] = Field(default=None, max_length=60)
    estimated_price: Optional[float] = Field(default=None, ge=0, le=1000000)


class ShoppingItemPatchIn(BaseModel):
    item: Optional[str] = Field(default=None, min_length=1, max_length=200)
    quantity: Optional[str] = Field(default=None, max_length=60)
    estimated_price: Optional[float] = Field(default=None, ge=0, le=1000000)
    status: Optional[str] = None

    @field_validator("status")
    @classmethod
    def _status(cls, v):
        if v is not None and v not in ("pending", "bought"):
            raise ValueError("status must be 'pending' or 'bought'")
        return v


class CookingIn(BaseModel):
    day_of_week: int = Field(ge=0, le=6)
    meal: str
    member_user_id: int

    @field_validator("meal")
    @classmethod
    def _meal(cls, v: str) -> str:
        v = v.strip().lower()
        if v not in MEALS:
            raise ValueError(f"meal must be one of {', '.join(MEALS)}")
        return v


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
def dec(value) -> Decimal:
    """Exact Decimal for money math (never binary float)."""
    try:
        return Decimal(str(value if value is not None else 0))
    except (InvalidOperation, ValueError):
        return Decimal("0")


def money(value) -> float:
    """JSON-safe number, rounded half-up to 2dp via Decimal."""
    return float(dec(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def active_membership(db: Session, user_id: int) -> Optional[RoomMember]:
    return (
        db.query(RoomMember)
        .filter(RoomMember.user_id == user_id, RoomMember.is_active.is_(True))
        .first()
    )


def require_room(db: Session, user: User) -> RoomMember:
    membership = active_membership(db, user.id)
    if not membership:
        raise HTTPException(status_code=403, detail="Join or create a room first")
    return membership


def require_admin(membership: RoomMember) -> None:
    if membership.role != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")


def active_members(db: Session, room_id: int) -> List[RoomMember]:
    return (
        db.query(RoomMember)
        .filter(RoomMember.room_id == room_id, RoomMember.is_active.is_(True))
        .order_by(RoomMember.joined_at, RoomMember.id)
        .all()
    )


def user_dict(db: Session, user: User, include_room: bool = False) -> dict:
    membership = active_membership(db, user.id)
    data = {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "phone": user.phone,
        "room_id": membership.room_id if membership else None,
        "role": membership.role if membership else None,
    }
    if include_room:
        data["room"] = room_dict(membership.room, membership.role) if membership else None
    return data


def room_dict(room: Room, role: Optional[str] = None) -> dict:
    data = {
        "id": room.id,
        "name": room.name,
        "invite_code": room.invite_code,
        "default_contribution": money(room.default_contribution),
    }
    if role is not None:
        data["role"] = role
    return data


def member_dict(m: RoomMember) -> dict:
    return {
        "user_id": m.user_id,
        "name": m.user.name,
        "email": m.user.email,
        "phone": m.user.phone,
        "role": m.role,
        "monthly_contribution": money(m.effective_contribution),
        "is_active": bool(m.is_active),
    }


def parse_month(month: Optional[str]):
    """Return (label, start_date, next_month_start, prev_label, prev_start)."""
    if not month:
        today = today_ist()
        month = f"{today.year:04d}-{today.month:02d}"
    match = re.fullmatch(r"(\d{4})-(\d{2})", month.strip())
    if not match:
        raise HTTPException(status_code=422, detail="month must be YYYY-MM")
    year, mon = int(match.group(1)), int(match.group(2))
    if not 1 <= mon <= 12:
        raise HTTPException(status_code=422, detail="month must be YYYY-MM")
    start = date(year, mon, 1)
    nxt = date(year + (mon == 12), 1 if mon == 12 else mon + 1, 1)
    prev = date(year - (mon == 1), 12 if mon == 1 else mon - 1, 1)
    return f"{year:04d}-{mon:02d}", start, nxt, f"{prev.year:04d}-{prev.month:02d}", prev


def _sum(db: Session, model, room_id: int, start: Optional[date] = None,
         end: Optional[date] = None) -> Decimal:
    q = db.query(func.coalesce(func.sum(model.amount), 0)).filter(model.room_id == room_id)
    if start is not None:
        q = q.filter(model.date >= start)
    if end is not None:
        q = q.filter(model.date < end)
    return dec(q.scalar())


def _expense_sum(db: Session, room_id: int, start: Optional[date] = None,
                 end: Optional[date] = None, source: str = "Room Fund") -> Decimal:
    """Expense total for one payment source.

    Personal expenses never touch the shared room balance. Legacy rows
    with NULL/unknown source count as Room Fund (the old default).
    """
    q = db.query(func.coalesce(func.sum(Expense.amount), 0)).filter(
        Expense.room_id == room_id)
    if source == "Personal":
        q = q.filter(func.lower(func.coalesce(Expense.payment_source, "")) == "personal")
    else:
        q = q.filter(func.lower(func.coalesce(Expense.payment_source, "room fund")) != "personal")
    if start is not None:
        q = q.filter(Expense.date >= start)
    if end is not None:
        q = q.filter(Expense.date < end)
    return dec(q.scalar())


def notify(db: Session, room_id: int, user_id: Optional[int], type_: str,
           title: str, message: str, dedupe_key: Optional[str] = None) -> None:
    if dedupe_key and db.query(Notification).filter(
        Notification.dedupe_key == dedupe_key
    ).first():
        return
    db.add(Notification(
        room_id=room_id, user_id=user_id, type=type_, title=title,
        message=message, dedupe_key=dedupe_key,
    ))


def generate_contribution_due(db: Session, membership: RoomMember) -> None:
    """Lazily create contribution-due notifications for the current month.

    One per unpaid active member per month (dedupe_key), addressed to
    that member only.
    """
    today = today_ist()
    label, start, nxt, _, _ = parse_month(f"{today.year:04d}-{today.month:02d}")
    changed = False
    for m in active_members(db, membership.room_id):
        expected = m.effective_contribution
        if expected <= 0:
            continue
        paid = dec(
            db.query(func.coalesce(func.sum(Contribution.amount), 0))
            .filter(
                Contribution.room_id == membership.room_id,
                Contribution.member_user_id == m.user_id,
                Contribution.date >= start,
                Contribution.date < nxt,
            )
            .scalar()
        )
        if paid < expected:
            key = f"contribution_due:{membership.room_id}:{m.user_id}:{label}"
            if not db.query(Notification).filter(
                Notification.dedupe_key == key
            ).first():
                notify(
                    db, membership.room_id, m.user_id, "contribution_due",
                    "Contribution due",
                    f"Your contribution of ₹{money(expected - paid):,.0f} "
                    f"for {label} is still pending.",
                    dedupe_key=key,
                )
                changed = True
    if changed:
        db.commit()


def month_snapshot(db: Session, room_id: int, label: str):
    """Per-member expected contributions for a month: [(user_id, name, Decimal)].

    Current/future month: sync snapshot rows from active members (so the
    month freezes as it becomes history). Past month: read snapshot rows
    only — viewing history NEVER writes. If a past month predates
    snapshots, fall back to current members without persisting.
    Returns (rows, budget_total Decimal, is_snapshot bool).
    """
    today = today_ist()
    current_label = f"{today.year:04d}-{today.month:02d}"
    rows = (db.query(MonthlyMemberSnapshot)
            .filter(MonthlyMemberSnapshot.room_id == room_id,
                    MonthlyMemberSnapshot.month == label)
            .order_by(MonthlyMemberSnapshot.id).all())
    if label >= current_label:
        by_user = {r.user_id: r for r in rows}
        changed = False
        for m in active_members(db, room_id):
            expected = dec(m.effective_contribution)
            row = by_user.get(m.user_id)
            if row is None:
                row = MonthlyMemberSnapshot(
                    room_id=room_id, month=label, user_id=m.user_id,
                    member_name=m.user.name, expected_amount=expected)
                db.add(row); rows.append(row); changed = True
            elif dec(row.expected_amount) != expected or row.member_name != m.user.name:
                row.expected_amount = expected
                row.member_name = m.user.name
                changed = True
        # Budget total mirrors the snapshot for the live month.
        total = sum((dec(r.expected_amount) for r in rows), Decimal("0"))
        budget_row = (db.query(MonthlyBudget)
                      .filter(MonthlyBudget.room_id == room_id,
                              MonthlyBudget.month == label).first())
        if budget_row is None:
            db.add(MonthlyBudget(room_id=room_id, month=label, expected_total=total))
            changed = True
        elif dec(budget_row.expected_total) != total:
            budget_row.expected_total = total
            changed = True
        if changed:
            db.commit()
        return ([(r.user_id, r.member_name, dec(r.expected_amount)) for r in rows],
                total, True)
    if rows:
        total = sum((dec(r.expected_amount) for r in rows), Decimal("0"))
        return ([(r.user_id, r.member_name, dec(r.expected_amount)) for r in rows],
                total, True)
    # Pre-snapshot history. If the month has real activity (or a legacy
    # budget row), backfill snapshot rows ONCE from current effective
    # amounts, then never touch them again — later member/amount changes
    # cannot rewrite that month. Months before the room existed (no
    # activity) report zero instead of inventing a budget.
    budget_row = (db.query(MonthlyBudget)
                  .filter(MonthlyBudget.room_id == room_id,
                          MonthlyBudget.month == label).first())
    _, m_start, m_next, _, _ = parse_month(label)
    has_activity = bool(
        db.query(Contribution.id).filter(
            Contribution.room_id == room_id,
            Contribution.date >= m_start, Contribution.date < m_next).first()
        or db.query(Expense.id).filter(
            Expense.room_id == room_id,
            Expense.date >= m_start, Expense.date < m_next).first())
    if not has_activity and budget_row is None:
        return [], Decimal("0"), True
    members = active_members(db, room_id)
    est_rows = []
    for m in members:
        row = MonthlyMemberSnapshot(
            room_id=room_id, month=label, user_id=m.user_id,
            member_name=m.user.name, expected_amount=dec(m.effective_contribution))
        db.add(row); est_rows.append(row)
    db.commit()
    total = dec(budget_row.expected_total) if budget_row else sum(
        (dec(r.expected_amount) for r in est_rows), Decimal("0"))
    return ([(r.user_id, r.member_name, dec(r.expected_amount)) for r in est_rows],
            total, True)


def contribution_status(expected: Decimal, paid: Decimal) -> str:
    if expected <= 0:
        return "Exempt"
    if paid >= expected:
        return "Paid"
    if paid > 0:
        return "Partially Paid"
    return "Pending"


def generate_invite_code(db: Session) -> str:
    alphabet = string.ascii_uppercase + string.digits
    for _ in range(50):
        code = "".join(secrets.choice(alphabet) for _ in range(6))
        if not db.query(Room).filter(Room.invite_code == code).first():
            return code
    raise HTTPException(status_code=500, detail="Could not generate an invite code")


def get_or_create_category(db: Session, name: str) -> ExpenseCategory:
    name = name.strip()
    cat = (
        db.query(ExpenseCategory)
        .filter(func.lower(ExpenseCategory.name) == name.lower())
        .first()
    )
    if not cat:
        cat = ExpenseCategory(name=name)
        db.add(cat)
        db.flush()
    return cat


def require_room_member(db: Session, room_id: int, user_id: int) -> RoomMember:
    m = (
        db.query(RoomMember)
        .filter(
            RoomMember.room_id == room_id,
            RoomMember.user_id == user_id,
            RoomMember.is_active.is_(True),
        )
        .first()
    )
    if not m:
        raise HTTPException(status_code=404, detail="Member not found in your room")
    return m


# --------------------------------------------------------------------------
# Health + Auth
# --------------------------------------------------------------------------
@app.get("/health")
@app.get("/api/health")
def health():
    return {"status": "ok", "app": "RoomMate"}


# --------------------------------------------------------------------------
# Email OTP verification (registration)
# --------------------------------------------------------------------------
OTP_EXPIRY_MINUTES = 10
OTP_MAX_ATTEMPTS = 5


def _otp_hash(email: str, code: str) -> str:
    return hashlib.sha256(f"{JWT_SECRET}:{email}:{code}".encode()).hexdigest()


def send_otp_email(email: str, code: str) -> None:
    """Send the verification code via Brevo. Raises HTTPException on
    missing config (503) or delivery failure (502); never leaks the code."""
    api_key = os.getenv("BREVO_API_KEY", "")
    if not api_key:
        raise HTTPException(status_code=503,
                            detail="Email service not configured")
    sender = os.getenv("EMAIL_FROM", "rmarulbabu@gmail.com")
    body = _json.dumps({
        "sender": {"name": "RoomMate", "email": sender},
        "to": [{"email": email}],
        "subject": "Your RoomMate verification code",
        "textContent": (
            f"Your RoomMate verification code is {code}.\n\n"
            f"It expires in {OTP_EXPIRY_MINUTES} minutes. "
            "If you did not request this, you can ignore this email."
        ),
        "htmlContent": (
            "<p>Your RoomMate verification code is "
            f"<strong style=\"font-size:20px\">{code}</strong>.</p>"
            f"<p>It expires in {OTP_EXPIRY_MINUTES} minutes. "
            "If you did not request this, you can ignore this email.</p>"
        ),
    }).encode()
    req = urllib.request.Request(
        "https://api.brevo.com/v3/smtp/email",
        data=body,
        method="POST",
        headers={
            "api-key": api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            if resp.status >= 300:
                raise HTTPException(
                    status_code=502,
                    detail="Could not send verification email. Try again.")
    except HTTPException:
        raise
    except Exception:
        logger.exception("Brevo OTP email failed")
        raise HTTPException(
            status_code=502,
            detail="Could not send verification email. Try again.")


@app.post("/api/auth/send-otp")
def send_otp(payload: SendOtpIn, request: Request, db: Session = Depends(get_db)):
    rate_limit(request, "send-otp", 10)
    if db.query(User).filter(User.email == payload.email).first():
        raise HTTPException(status_code=409,
                            detail="Email already registered. Login instead.")
    code = f"{secrets.randbelow(1000000):06d}"
    # Send first: if email is not configured / delivery fails, no code
    # is stored and any previous code stays valid.
    send_otp_email(payload.email, code)
    # Invalidate previous codes for this email + purpose.
    db.query(EmailOtp).filter(
        EmailOtp.email == payload.email,
        EmailOtp.purpose == "register",
    ).delete(synchronize_session=False)
    db.add(EmailOtp(
        email=payload.email,
        code_hash=_otp_hash(payload.email, code),
        purpose="register",
        expires_at=datetime.now(timezone.utc).replace(tzinfo=None)
        + timedelta(minutes=OTP_EXPIRY_MINUTES),
        attempts=0,
    ))
    db.commit()
    return {"message": "Verification code sent to your email",
            "expires_in": OTP_EXPIRY_MINUTES * 60}


def _verify_registration_otp(db: Session, email: str, code: str) -> None:
    """Validate the OTP; on success delete it. Raises HTTPException."""
    row = (
        db.query(EmailOtp)
        .filter(EmailOtp.email == email, EmailOtp.purpose == "register")
        .order_by(EmailOtp.id.desc())
        .first()
    )
    if not row:
        raise HTTPException(
            status_code=400,
            detail="Request a verification code first, then enter it here.")
    expires_at = row.expires_at
    if expires_at.tzinfo is not None:
        expires_at = expires_at.replace(tzinfo=None)
    if datetime.now(timezone.utc).replace(tzinfo=None) > expires_at:
        db.delete(row)
        db.commit()
        raise HTTPException(
            status_code=400,
            detail="Verification code expired. Request a new code.")
    if row.attempts >= OTP_MAX_ATTEMPTS:
        raise HTTPException(
            status_code=400,
            detail="Too many wrong attempts. Request a new code.")
    if not hmac.compare_digest(row.code_hash, _otp_hash(email, code)):
        row.attempts += 1
        db.commit()
        raise HTTPException(status_code=400,
                            detail="Incorrect verification code. Check and try again.")
    db.query(EmailOtp).filter(
        EmailOtp.email == email, EmailOtp.purpose == "register",
    ).delete(synchronize_session=False)


@app.post("/api/auth/register", status_code=201)
def register(payload: RegisterIn, request: Request, db: Session = Depends(get_db)):
    rate_limit(request, "register", 10)
    if db.query(User).filter(User.email == payload.email).first():
        raise HTTPException(status_code=409, detail="Email already registered")
    _verify_registration_otp(db, payload.email, payload.otp)
    user = User(
        name=payload.name,
        email=payload.email,
        phone=payload.phone,
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return {"token": create_token(user), "user": user_dict(db, user)}


@app.post("/api/auth/login")
def login(payload: LoginIn, request: Request, db: Session = Depends(get_db)):
    rate_limit(request, "login", 20)
    user = db.query(User).filter(User.email == payload.email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    return {"token": create_token(user), "user": user_dict(db, user)}


@app.post("/api/auth/google")
def google_login(payload: GoogleIn, db: Session = Depends(get_db)):
    client_id = os.getenv("GOOGLE_CLIENT_ID", "")
    if not client_id:
        raise HTTPException(status_code=503, detail="Google login not configured")
    url = "https://oauth2.googleapis.com/tokeninfo?" + urllib.parse.urlencode(
        {"id_token": payload.credential})
    try:
        with urllib.request.urlopen(url, timeout=10) as resp:
            info = _json.loads(resp.read().decode())
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid Google token")
    if info.get("aud") != client_id or info.get("email_verified") not in ("true", True):
        raise HTTPException(status_code=401, detail="Invalid Google token")
    email = info.get("email", "").lower()
    if not email:
        raise HTTPException(status_code=401, detail="Google account has no email")
    user = db.query(User).filter(User.email.ilike(email)).first()
    if not user:
        name = (info.get("name") or email.split("@")[0]).strip()[:100] or "RoomMate User"
        user = User(name=name, email=email,
                    password_hash=hash_password(secrets.token_urlsafe(32)))
        db.add(user)
        try:
            db.commit()
        except Exception:
            db.rollback()
            user = db.query(User).filter(User.email.ilike(email)).first()
            if not user:
                raise HTTPException(status_code=500, detail="Could not create account. Try again.")
        db.refresh(user)
    return {"token": create_token(user), "user": user_dict(db, user, include_room=True)}


@app.get("/api/auth/me")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return user_dict(db, user, include_room=True)


# --------------------------------------------------------------------------
# Rooms
# --------------------------------------------------------------------------
@app.post("/api/rooms", status_code=201)
def create_room(payload: RoomCreateIn, user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    if active_membership(db, user.id):
        raise HTTPException(status_code=409, detail="You are already in a room")
    room = Room(
        name=payload.name.strip(),
        invite_code=generate_invite_code(db),
        default_contribution=dec(payload.default_contribution),
        created_by=user.id,
    )
    db.add(room)
    db.flush()
    db.add(RoomMember(room_id=room.id, user_id=user.id, role="admin", is_active=True))
    db.commit()
    db.refresh(room)
    return room_dict(room, role="admin")


@app.post("/api/rooms/join")
def join_room(payload: RoomJoinIn, request: Request,
              user: User = Depends(get_current_user),
              db: Session = Depends(get_db)):
    rate_limit(request, "join", 10)  # invite-code guessing guard
    room = (
        db.query(Room)
        .filter(func.upper(Room.invite_code) == payload.invite_code.strip().upper())
        .first()
    )
    if not room:
        raise HTTPException(status_code=404, detail="Invalid invite code")
    if active_membership(db, user.id):
        raise HTTPException(status_code=409, detail="You are already in a room")
    # Reactivate a previous (removed) membership of this same room.
    existing = (
        db.query(RoomMember)
        .filter(RoomMember.room_id == room.id, RoomMember.user_id == user.id)
        .first()
    )
    if existing:
        existing.is_active = True
        existing.role = "member"
    else:
        db.add(RoomMember(room_id=room.id, user_id=user.id, role="member", is_active=True))
    notify(db, room.id, None, "member_joined", "New roommate",
           f"{user.name} joined {room.name}.")
    db.commit()
    return room_dict(room, role="member")


@app.get("/api/rooms/me")
def my_room(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    membership = require_room(db, user)
    members = (
        db.query(RoomMember)
        .filter(RoomMember.room_id == membership.room_id)
        .order_by(RoomMember.is_active.desc(), RoomMember.joined_at, RoomMember.id)
        .all()
    )
    data = room_dict(membership.room, role=membership.role)
    data["members"] = [member_dict(m) for m in members]
    return data


@app.patch("/api/rooms/me")
def patch_room(payload: RoomPatchIn, user: User = Depends(get_current_user),
               db: Session = Depends(get_db)):
    membership = require_room(db, user)
    require_admin(membership)
    room = membership.room
    if payload.name is not None:
        room.name = payload.name.strip()
    if payload.default_contribution is not None:
        room.default_contribution = dec(payload.default_contribution)
    db.commit()
    db.refresh(room)
    return room_dict(room, role=membership.role)


@app.post("/api/rooms/me/members", status_code=201)
def add_member(payload: AddMemberIn, user: User = Depends(get_current_user),
               db: Session = Depends(get_db)):
    membership = require_room(db, user)
    require_admin(membership)
    target = db.query(User).filter(User.email == payload.email).first()
    if not target:
        raise HTTPException(status_code=404, detail="No registered user with that email")
    if active_membership(db, target.id):
        raise HTTPException(status_code=409, detail="That user is already in a room")
    existing = (
        db.query(RoomMember)
        .filter(RoomMember.room_id == membership.room_id,
                RoomMember.user_id == target.id)
        .first()
    )
    if existing:
        existing.is_active = True
        existing.role = "member"
        member = existing
    else:
        member = RoomMember(room_id=membership.room_id, user_id=target.id,
                            role="member", is_active=True)
        db.add(member)
    notify(db, membership.room_id, None, "member_joined", "New roommate",
           f"{target.name} was added to {membership.room.name}.")
    db.commit()
    db.refresh(member)
    return member_dict(member)


@app.delete("/api/rooms/me/members/{user_id}")
def remove_member(user_id: int, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    membership = require_room(db, user)
    require_admin(membership)
    if user_id == user.id:
        raise HTTPException(status_code=403, detail="You cannot remove yourself")
    target = (
        db.query(RoomMember)
        .filter(RoomMember.room_id == membership.room_id,
                RoomMember.user_id == user_id,
                RoomMember.is_active.is_(True))
        .first()
    )
    if not target:
        raise HTTPException(status_code=404, detail="Member not found in your room")
    if target.role == "admin":
        admins = (
            db.query(RoomMember)
            .filter(RoomMember.room_id == membership.room_id,
                    RoomMember.role == "admin",
                    RoomMember.is_active.is_(True))
            .count()
        )
        if admins <= 1:
            raise HTTPException(status_code=403, detail="Cannot remove the last admin")
    # Soft delete: history (contributions/expenses) is preserved.
    target.is_active = False
    db.commit()
    return {"detail": "Member removed", "user_id": user_id, "is_active": False}


@app.patch("/api/rooms/me/members/{user_id}")
def patch_member(user_id: int, payload: MemberPatchIn,
                 user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    membership = require_room(db, user)
    require_admin(membership)
    target = (
        db.query(RoomMember)
        .filter(RoomMember.room_id == membership.room_id,
                RoomMember.user_id == user_id)
        .first()
    )
    if not target:
        raise HTTPException(status_code=404, detail="Member not found in your room")
    if "monthly_contribution" in payload.model_fields_set:
        target.monthly_contribution = (dec(payload.monthly_contribution)
                                       if payload.monthly_contribution is not None else None)
    db.commit()
    db.refresh(target)
    return member_dict(target)


# --------------------------------------------------------------------------
# Dashboard
# --------------------------------------------------------------------------
@app.get("/api/dashboard")
def dashboard(month: Optional[str] = Query(default=None),
              user: User = Depends(get_current_user),
              db: Session = Depends(get_db)):
    membership = require_room(db, user)
    room_id = membership.room_id
    label, start, nxt, prev_label, prev_start = parse_month(month)

    snap_rows, budget, is_snapshot = month_snapshot(db, room_id, label)
    members = active_members(db, room_id)

    collected = _sum(db, Contribution, room_id, start, nxt)
    room_expenses = _expense_sum(db, room_id, start, nxt, "Room Fund")
    personal_expenses = _expense_sum(db, room_id, start, nxt, "Personal")
    # Room balance: personal expenses never reduce the shared fund.
    balance = collected - room_expenses

    prev_collected = _sum(db, Contribution, room_id, prev_start, start)
    prev_room_expenses = _expense_sum(db, room_id, prev_start, start, "Room Fund")
    prev_personal = _expense_sum(db, room_id, prev_start, start, "Personal")
    carry_forward = (_sum(db, Contribution, room_id, None, start)
                     - _expense_sum(db, room_id, None, start, "Room Fund"))

    today = today_ist()
    today_room = _expense_sum(db, room_id, today, today + timedelta(days=1), "Room Fund")
    today_personal = _expense_sum(db, room_id, today, today + timedelta(days=1), "Personal")

    member_status = []
    pending_total = Decimal("0")
    for user_id, name, expected in snap_rows:
        paid = dec(
            db.query(func.coalesce(func.sum(Contribution.amount), 0))
            .filter(Contribution.room_id == room_id,
                    Contribution.member_user_id == user_id,
                    Contribution.date >= start, Contribution.date < nxt)
            .scalar())
        pending_total += max(expected - paid, Decimal("0"))
        member_status.append({
            "user_id": user_id, "name": name,
            "expected": money(expected), "paid": money(paid),
            "pending": money(max(expected - paid, Decimal("0"))),
            "status": contribution_status(expected, paid),
        })

    if label == f"{today.year:04d}-{today.month:02d}":
        generate_contribution_due(db, membership)

    return {
        "month": label,
        "members_count": len(members),
        "monthly_budget": money(budget),
        "budget_is_snapshot": is_snapshot,
        "total_collected": money(collected),
        "total_expenses": money(room_expenses),
        "room_fund_expenses": money(room_expenses),
        "personal_expenses": money(personal_expenses),
        "remaining_balance": money(balance),
        "pending_contributions": money(pending_total),
        "today_expenses": money(today_room),
        "today_room_fund_expenses": money(today_room),
        "today_personal_expenses": money(today_personal),
        "month_expenses": money(room_expenses),
        "carry_forward_balance": money(carry_forward),
        "previous_month": {
            "month": prev_label,
            "collected": money(prev_collected),
            "expenses": money(prev_room_expenses),
            "room_fund_expenses": money(prev_room_expenses),
            "personal_expenses": money(prev_personal),
            "balance": money(prev_collected - prev_room_expenses),
        },
        "member_status": member_status,
    }


# --------------------------------------------------------------------------
# Contributions
# --------------------------------------------------------------------------
def contribution_dict(c: Contribution) -> dict:
    return {
        "id": c.id,
        "member_user_id": c.member_user_id,
        "member_name": c.member.name if c.member else None,
        "amount": money(c.amount),
        "date": c.date.isoformat(),
        "method": c.method,
        "reference": c.reference,
        "notes": c.notes,
        "created_by": c.created_by,
    }


def _get_contribution(db: Session, membership: RoomMember, contribution_id: int) -> Contribution:
    c = db.query(Contribution).filter(Contribution.id == contribution_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Contribution not found")
    if c.room_id != membership.room_id:
        raise HTTPException(status_code=403, detail="Contribution belongs to another room")
    return c


def _can_edit_contribution(membership: RoomMember, user: User, c: Contribution) -> bool:
    return (
        membership.role == "admin"
        or c.created_by == user.id
        or c.member_user_id == user.id
    )


@app.get("/api/contributions")
def list_contributions(month: Optional[str] = Query(default=None),
                       user: User = Depends(get_current_user),
                       db: Session = Depends(get_db)):
    membership = require_room(db, user)
    _, start, nxt, _, _ = parse_month(month)
    rows = (
        db.query(Contribution)
        .filter(
            Contribution.room_id == membership.room_id,
            Contribution.date >= start,
            Contribution.date < nxt,
        )
        .order_by(Contribution.date.desc(), Contribution.id.desc())
        .all()
    )
    return [contribution_dict(c) for c in rows]


@app.post("/api/contributions", status_code=201)
def create_contribution(payload: ContributionIn,
                        user: User = Depends(get_current_user),
                        db: Session = Depends(get_db)):
    membership = require_room(db, user)
    member_user_id = payload.member_user_id or user.id
    if member_user_id != user.id and membership.role != "admin":
        raise HTTPException(
            status_code=403, detail="Only an admin can add a contribution for someone else"
        )
    member = require_room_member(db, membership.room_id, member_user_id)
    contribution = Contribution(
        room_id=membership.room_id,
        member_user_id=member_user_id,
        amount=dec(payload.amount),
        date=payload.date,
        method=payload.method,
        reference=payload.reference,
        notes=payload.notes,
        created_by=user.id,
    )
    db.add(contribution)
    notify(
        db, membership.room_id, None, "contribution_added", "Contribution received",
        f"{member.user.name} contributed ₹{money(payload.amount):,.0f} "
        f"via {payload.method}.",
    )
    db.commit()
    db.refresh(contribution)
    return contribution_dict(contribution)


@app.patch("/api/contributions/{contribution_id}")
def patch_contribution(contribution_id: int, payload: ContributionPatchIn,
                       user: User = Depends(get_current_user),
                       db: Session = Depends(get_db)):
    membership = require_room(db, user)
    c = _get_contribution(db, membership, contribution_id)
    if not _can_edit_contribution(membership, user, c):
        raise HTTPException(status_code=403, detail="You cannot edit this contribution")
    data = payload.model_dump(exclude_unset=True)
    if "member_user_id" in data and data["member_user_id"] is not None:
        if data["member_user_id"] != c.member_user_id and membership.role != "admin":
            raise HTTPException(
                status_code=403, detail="Only an admin can reassign a contribution"
            )
        require_room_member(db, membership.room_id, data["member_user_id"])
    for field, value in data.items():
        if field == "amount" and value is not None:
            value = dec(value)
        if value is not None or field in ("reference", "notes"):
            setattr(c, field, value)
    db.commit()
    db.refresh(c)
    return contribution_dict(c)


@app.delete("/api/contributions/{contribution_id}")
def delete_contribution(contribution_id: int,
                        user: User = Depends(get_current_user),
                        db: Session = Depends(get_db)):
    membership = require_room(db, user)
    c = _get_contribution(db, membership, contribution_id)
    if not _can_edit_contribution(membership, user, c):
        raise HTTPException(status_code=403, detail="You cannot delete this contribution")
    db.delete(c)
    db.commit()
    return {"detail": "Contribution deleted", "id": contribution_id}


# --------------------------------------------------------------------------
# Expenses + categories
# --------------------------------------------------------------------------
def expense_dict(e: Expense) -> dict:
    return {
        "id": e.id,
        "title": e.title,
        "amount": money(e.amount),
        "category": e.category.name if e.category else None,
        "date": e.date.isoformat(),
        "purchased_by": e.purchased_by,
        "purchased_by_name": e.purchaser.name if e.purchaser else None,
        "payment_source": e.payment_source,
        "description": e.description,
        "bill_image_url": e.bill_image_url,
        "created_by": e.created_by,
    }


def _get_expense(db: Session, membership: RoomMember, expense_id: int) -> Expense:
    e = db.query(Expense).filter(Expense.id == expense_id).first()
    if not e:
        raise HTTPException(status_code=404, detail="Expense not found")
    if e.room_id != membership.room_id:
        raise HTTPException(status_code=403, detail="Expense belongs to another room")
    return e


def _can_edit_expense(membership: RoomMember, user: User, e: Expense) -> bool:
    return (
        membership.role == "admin"
        or e.created_by == user.id
        or e.purchased_by == user.id
    )


@app.get("/api/categories")
def list_categories(user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    rows = db.query(ExpenseCategory).order_by(ExpenseCategory.id).all()
    return [{"id": c.id, "name": c.name} for c in rows]


@app.get("/api/expenses")
def list_expenses(month: Optional[str] = Query(default=None),
                  search: Optional[str] = Query(default=None),
                  category: Optional[str] = Query(default=None),
                  member_id: Optional[int] = Query(default=None),
                  date_from: Optional[date] = Query(default=None),
                  date_to: Optional[date] = Query(default=None),
                  user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    membership = require_room(db, user)
    room_id = membership.room_id
    _, m_start, m_next, _, _ = parse_month(month)

    q = db.query(Expense).filter(Expense.room_id == room_id)
    # Month filter applies unless an explicit date range is given.
    if date_from is None and date_to is None:
        q = q.filter(Expense.date >= m_start, Expense.date < m_next)
    if date_from is not None:
        q = q.filter(Expense.date >= date_from)
    if date_to is not None:
        q = q.filter(Expense.date <= date_to)
    if search:
        like = f"%{search.strip()}%"
        q = q.filter(or_(Expense.title.ilike(like), Expense.description.ilike(like)))
    if category:
        q = q.join(ExpenseCategory).filter(
            func.lower(ExpenseCategory.name) == category.strip().lower()
        )
    if member_id is not None:
        q = q.filter(Expense.purchased_by == member_id)

    rows = q.order_by(Expense.date.desc(), Expense.id.desc()).all()
    filtered_room = sum((dec(r.amount) for r in rows
                         if (r.payment_source or "Room Fund").lower() != "personal"),
                        Decimal("0"))
    filtered_personal = sum((dec(r.amount) for r in rows
                             if (r.payment_source or "").lower() == "personal"),
                            Decimal("0"))

    today = today_ist()
    week_start = today - timedelta(days=today.weekday())  # Monday
    totals = {
        "today": money(_expense_sum(db, room_id, today, today + timedelta(days=1))),
        "today_personal": money(_expense_sum(
            db, room_id, today, today + timedelta(days=1), "Personal")),
        "week": money(_expense_sum(db, room_id, week_start, week_start + timedelta(days=7))),
        "month": money(_expense_sum(db, room_id, m_start, m_next)),
        "month_personal": money(_expense_sum(db, room_id, m_start, m_next, "Personal")),
        "filtered_total": money(filtered_room + filtered_personal),
        "filtered_room_fund": money(filtered_room),
        "filtered_personal": money(filtered_personal),
    }
    return {"items": [expense_dict(e) for e in rows], "totals": totals}


@app.post("/api/expenses", status_code=201)
def create_expense(payload: ExpenseIn, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    membership = require_room(db, user)
    purchased_by = payload.purchased_by or user.id
    if purchased_by != user.id and membership.role != "admin":
        raise HTTPException(
            status_code=403,
            detail="Only an admin can record an expense for someone else")
    purchaser = require_room_member(db, membership.room_id, purchased_by)
    category = get_or_create_category(db, payload.category)
    expense = Expense(
        room_id=membership.room_id,
        title=payload.title.strip(),
        amount=dec(payload.amount),
        category_id=category.id,
        date=payload.date,
        purchased_by=purchased_by,
        payment_source=payload.payment_source or "Room Fund",
        description=payload.description,
        bill_image_url=payload.bill_image_url,
        created_by=user.id,
    )
    db.add(expense)
    notify(
        db, membership.room_id, None, "expense_added", "New expense",
        f"{purchaser.user.name} spent ₹{money(payload.amount):,.0f} "
        f"on {payload.title.strip()} ({category.name}).",
    )
    db.flush()

    # Low-balance warning for the expense's month (room-wide, once a day).
    label, start, nxt, _, _ = parse_month(
        f"{payload.date.year:04d}-{payload.date.month:02d}"
    )
    balance = (_sum(db, Contribution, membership.room_id, start, nxt)
               - _expense_sum(db, membership.room_id, start, nxt, "Room Fund"))
    if balance < LOW_BALANCE_THRESHOLD:
        notify(
            db, membership.room_id, None, "low_balance", "Low balance",
            f"Room balance for {label} is ₹{balance:,.0f}. "
            "Consider collecting contributions.",
            dedupe_key=f"low_balance:{membership.room_id}:{today_ist().isoformat()}",
        )
    db.commit()
    db.refresh(expense)
    return expense_dict(expense)


@app.patch("/api/expenses/{expense_id}")
def patch_expense(expense_id: int, payload: ExpensePatchIn,
                  user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    membership = require_room(db, user)
    e = _get_expense(db, membership, expense_id)
    if not _can_edit_expense(membership, user, e):
        raise HTTPException(status_code=403, detail="You cannot edit this expense")
    data = payload.model_dump(exclude_unset=True)
    if data.get("category"):
        e.category_id = get_or_create_category(db, data.pop("category")).id
    if data.get("purchased_by") is not None:
        if data["purchased_by"] != e.purchased_by and membership.role != "admin":
            raise HTTPException(
                status_code=403, detail="Only an admin can reassign an expense")
        require_room_member(db, membership.room_id, data["purchased_by"])
    for field, value in data.items():
        if field == "amount" and value is not None:
            value = dec(value)
        if value is not None or field in ("description", "bill_image_url"):
            setattr(e, field, value)
    db.commit()
    db.refresh(e)
    return expense_dict(e)


@app.delete("/api/expenses/{expense_id}")
def delete_expense(expense_id: int, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    membership = require_room(db, user)
    e = _get_expense(db, membership, expense_id)
    if not _can_edit_expense(membership, user, e):
        raise HTTPException(status_code=403, detail="You cannot delete this expense")
    db.delete(e)
    db.commit()
    return {"detail": "Expense deleted", "id": expense_id}


# --------------------------------------------------------------------------
# Reports
# --------------------------------------------------------------------------
@app.get("/api/reports")
def reports(month: Optional[str] = Query(default=None),
            user: User = Depends(get_current_user),
            db: Session = Depends(get_db)):
    membership = require_room(db, user)
    room_id = membership.room_id
    label, start, nxt, prev_label, prev_start = parse_month(month)
    room_fund_only = func.lower(func.coalesce(Expense.payment_source, "room fund")) != "personal"

    daily_rows = (
        db.query(Expense.date, func.coalesce(func.sum(Expense.amount), 0))
        .filter(Expense.room_id == room_id, room_fund_only,
                Expense.date >= start, Expense.date < nxt)
        .group_by(Expense.date).order_by(Expense.date).all())
    category_rows = (
        db.query(ExpenseCategory.name, func.coalesce(func.sum(Expense.amount), 0))
        .join(Expense, Expense.category_id == ExpenseCategory.id)
        .filter(Expense.room_id == room_id, room_fund_only,
                Expense.date >= start, Expense.date < nxt)
        .group_by(ExpenseCategory.name)
        .order_by(func.sum(Expense.amount).desc()).all())
    member_rows = (
        db.query(User.name, func.coalesce(func.sum(Contribution.amount), 0))
        .join(Contribution, Contribution.member_user_id == User.id)
        .filter(Contribution.room_id == room_id,
                Contribution.date >= start, Contribution.date < nxt)
        .group_by(User.id, User.name)
        .order_by(func.sum(Contribution.amount).desc()).all())

    snap_rows, budget, is_snapshot = month_snapshot(db, room_id, label)
    collected = _sum(db, Contribution, room_id, start, nxt)
    spent = _expense_sum(db, room_id, start, nxt, "Room Fund")
    personal = _expense_sum(db, room_id, start, nxt, "Personal")
    prev_collected = _sum(db, Contribution, room_id, prev_start, start)
    prev_spent = _expense_sum(db, room_id, prev_start, start, "Room Fund")
    prev_personal = _expense_sum(db, room_id, prev_start, start, "Personal")

    # Member-wise summary (snapshot expected + actuals).
    member_summary = []
    for user_id, name, expected in snap_rows:
        paid = dec(db.query(func.coalesce(func.sum(Contribution.amount), 0))
                   .filter(Contribution.room_id == room_id,
                           Contribution.member_user_id == user_id,
                           Contribution.date >= start, Contribution.date < nxt)
                   .scalar())
        bought_room = dec(db.query(func.coalesce(func.sum(Expense.amount), 0))
                          .filter(Expense.room_id == room_id, room_fund_only,
                                  Expense.purchased_by == user_id,
                                  Expense.date >= start, Expense.date < nxt).scalar())
        bought_personal = dec(db.query(func.coalesce(func.sum(Expense.amount), 0))
                              .filter(Expense.room_id == room_id,
                                      func.lower(func.coalesce(
                                          Expense.payment_source, "")) == "personal",
                                      Expense.purchased_by == user_id,
                                      Expense.date >= start, Expense.date < nxt).scalar())
        member_summary.append({
            "user_id": user_id, "name": name, "expected": money(expected),
            "contributed": money(paid), "pending": money(max(expected - paid, Decimal("0"))),
            "status": contribution_status(expected, paid),
            "room_fund_purchases": money(bought_room),
            "personal_expenses": money(bought_personal),
        })

    # Shared-fund transaction history with running balance (this month).
    txns = []
    for c in (db.query(Contribution)
              .filter(Contribution.room_id == room_id,
                      Contribution.date >= start, Contribution.date < nxt).all()):
        txns.append({"date": c.date, "id": c.id, "kind": "contribution",
                     "label": f"Contribution — {c.member.name if c.member else ''}",
                     "amount": dec(c.amount)})
    for e in (db.query(Expense)
              .filter(Expense.room_id == room_id, room_fund_only,
                      Expense.date >= start, Expense.date < nxt).all()):
        txns.append({"date": e.date, "id": e.id, "kind": "expense",
                     "label": e.title, "amount": -dec(e.amount)})
    txns.sort(key=lambda t: (t["date"], t["kind"], t["id"]))
    running = (_sum(db, Contribution, room_id, None, start)
               - _expense_sum(db, room_id, None, start, "Room Fund"))
    fund_history = []
    for t in txns:
        running += t["amount"]
        fund_history.append({"date": t["date"].isoformat(), "kind": t["kind"],
                             "label": t["label"], "amount": money(t["amount"]),
                             "balance_after": money(running)})

    return {
        "month": label,
        "daily": [{"date": d.isoformat(), "total": money(t)} for d, t in daily_rows],
        "by_category": [{"category": c, "total": money(t)} for c, t in category_rows],
        "by_member_contributions": [{"name": n, "total": money(t)} for n, t in member_rows],
        "member_summary": member_summary,
        "fund_history": fund_history,
        "budget_vs_spending": {
            "budget": money(budget), "budget_is_snapshot": is_snapshot,
            "collected": money(collected), "spent": money(spent),
            "room_fund_expenses": money(spent), "personal_expenses": money(personal),
            "balance": money(collected - spent),
        },
        "previous_month_comparison": {
            "current": {"collected": money(collected), "expenses": money(spent),
                        "personal_expenses": money(personal)},
            "previous": {"month": prev_label, "collected": money(prev_collected),
                         "expenses": money(prev_spent),
                         "personal_expenses": money(prev_personal)},
        },
    }


# --------------------------------------------------------------------------
# Cooking schedule
# --------------------------------------------------------------------------
def cooking_dict(c: CookingSchedule) -> dict:
    return {
        "id": c.id,
        "day_of_week": c.day_of_week,
        "meal": c.meal,
        "member_user_id": c.member_user_id,
        "member_name": c.member.name if c.member else None,
    }


@app.get("/api/cooking")
def list_cooking(user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    membership = require_room(db, user)
    rows = (
        db.query(CookingSchedule)
        .filter(CookingSchedule.room_id == membership.room_id)
        .order_by(CookingSchedule.day_of_week, CookingSchedule.meal)
        .all()
    )
    return [cooking_dict(c) for c in rows]


@app.put("/api/cooking")
def upsert_cooking(payload: CookingIn, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    membership = require_room(db, user)
    if payload.member_user_id != user.id and membership.role != "admin":
        raise HTTPException(
            status_code=403, detail="Only an admin can assign cooking to someone else")
    require_room_member(db, membership.room_id, payload.member_user_id)
    row = (
        db.query(CookingSchedule)
        .filter(
            CookingSchedule.room_id == membership.room_id,
            CookingSchedule.day_of_week == payload.day_of_week,
            CookingSchedule.meal == payload.meal,
        )
        .first()
    )
    if row:
        row.member_user_id = payload.member_user_id
    else:
        row = CookingSchedule(
            room_id=membership.room_id,
            day_of_week=payload.day_of_week,
            meal=payload.meal,
            member_user_id=payload.member_user_id,
        )
        db.add(row)
    db.commit()
    db.refresh(row)
    return cooking_dict(row)


@app.delete("/api/cooking/{schedule_id}")
def delete_cooking(schedule_id: int, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    membership = require_room(db, user)
    row = db.query(CookingSchedule).filter(CookingSchedule.id == schedule_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Cooking schedule entry not found")
    if row.room_id != membership.room_id:
        raise HTTPException(status_code=403, detail="Entry belongs to another room")
    if membership.role != "admin" and row.member_user_id != user.id:
        raise HTTPException(
            status_code=403, detail="Only an admin or the assigned member can clear this"
        )
    db.delete(row)
    db.commit()
    return {"detail": "Cooking schedule entry deleted", "id": schedule_id}


# --------------------------------------------------------------------------
# Grocery shopping list
# --------------------------------------------------------------------------
def shopping_dict(i: ShoppingItem) -> dict:
    return {"id": i.id, "item": i.item, "quantity": i.quantity,
            "estimated_price": money(i.estimated_price) if i.estimated_price is not None else None,
            "status": i.status, "added_by": i.added_by,
            "added_by_name": i.adder.name if i.adder else None,
            "bought_by_name": i.buyer.name if i.buyer else None,
            "created_at": i.created_at.isoformat() if i.created_at else None}


@app.get("/api/shopping")
def list_shopping(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    membership = require_room(db, user)
    rows = (db.query(ShoppingItem)
            .filter(ShoppingItem.room_id == membership.room_id)
            .order_by(ShoppingItem.status.asc(), ShoppingItem.id.desc()).all())
    pending_total = sum((dec(r.estimated_price) for r in rows
                         if r.status == "pending" and r.estimated_price is not None),
                        Decimal("0"))
    return {"items": [shopping_dict(r) for r in rows],
            "pending_estimated_total": money(pending_total)}


@app.post("/api/shopping", status_code=201)
def create_shopping(payload: ShoppingItemIn, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    membership = require_room(db, user)
    item = ShoppingItem(room_id=membership.room_id, item=payload.item.strip(),
                        quantity=(payload.quantity or "").strip() or None,
                        estimated_price=(dec(payload.estimated_price)
                                         if payload.estimated_price is not None else None),
                        status="pending", added_by=user.id)
    db.add(item); db.commit(); db.refresh(item)
    return shopping_dict(item)


def _get_shopping(db, membership, item_id):
    row = db.query(ShoppingItem).filter(ShoppingItem.id == item_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Shopping item not found")
    if row.room_id != membership.room_id:
        raise HTTPException(status_code=403, detail="Item belongs to another room")
    return row


@app.patch("/api/shopping/{item_id}")
def patch_shopping(item_id: int, payload: ShoppingItemPatchIn,
                   user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    membership = require_room(db, user)
    row = _get_shopping(db, membership, item_id)
    data = payload.model_dump(exclude_unset=True)
    if "item" in data and data["item"]:
        row.item = data["item"].strip()
    if "quantity" in data:
        row.quantity = (data["quantity"] or "").strip() or None
    if "estimated_price" in data:
        row.estimated_price = (dec(data["estimated_price"])
                               if data["estimated_price"] is not None else None)
    if data.get("status"):
        row.status = data["status"]
        row.bought_by = user.id if data["status"] == "bought" else None
    db.commit(); db.refresh(row)
    return shopping_dict(row)


@app.delete("/api/shopping/{item_id}")
def delete_shopping(item_id: int, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    membership = require_room(db, user)
    row = _get_shopping(db, membership, item_id)
    if membership.role != "admin" and row.added_by != user.id:
        raise HTTPException(status_code=403, detail="Only the adder or an admin can delete this")
    db.delete(row); db.commit()
    return {"detail": "Shopping item deleted", "id": item_id}


# --------------------------------------------------------------------------
# Notifications
# --------------------------------------------------------------------------
def notification_dict(n: Notification, read_ids=None) -> dict:
    is_read = (n.id in read_ids) if read_ids is not None else bool(n.is_read)
    return {
        "id": n.id, "room_id": n.room_id, "user_id": n.user_id,
        "type": n.type, "title": n.title, "message": n.message,
        "is_read": bool(is_read),
        "created_at": n.created_at.isoformat() if n.created_at else None,
    }


def _read_ids(db: Session, user_id: int):
    return {r.notification_id for r in
            db.query(NotificationRead).filter(NotificationRead.user_id == user_id).all()}


def _mark_read(db: Session, notification_id: int, user_id: int) -> None:
    exists = (db.query(NotificationRead)
              .filter(NotificationRead.notification_id == notification_id,
                      NotificationRead.user_id == user_id).first())
    if not exists:
        db.add(NotificationRead(notification_id=notification_id, user_id=user_id))


def _visible_notifications(db: Session, membership: RoomMember, user: User):
    return db.query(Notification).filter(
        Notification.room_id == membership.room_id,
        or_(Notification.user_id.is_(None), Notification.user_id == user.id),
    )


@app.get("/api/notifications")
def list_notifications(user: User = Depends(get_current_user),
                       db: Session = Depends(get_db)):
    membership = require_room(db, user)
    generate_contribution_due(db, membership)
    rows = (
        _visible_notifications(db, membership, user)
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .limit(100)
        .all()
    )
    read_ids = _read_ids(db, user.id)
    return [notification_dict(n, read_ids) for n in rows]


@app.post("/api/notifications/read-all")
def read_all_notifications(user: User = Depends(get_current_user),
                           db: Session = Depends(get_db)):
    membership = require_room(db, user)
    read_ids = _read_ids(db, user.id)
    updated = 0
    for n in _visible_notifications(db, membership, user).all():
        if n.id not in read_ids:
            _mark_read(db, n.id, user.id)
            updated += 1
    db.commit()
    return {"detail": "All notifications marked as read", "updated": updated}


@app.patch("/api/notifications/{notification_id}/read")
def read_notification(notification_id: int,
                      user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)):
    membership = require_room(db, user)
    n = (
        _visible_notifications(db, membership, user)
        .filter(Notification.id == notification_id)
        .first()
    )
    if not n:
        # Distinguish "exists but not yours" (403) from missing (404).
        exists = db.query(Notification).filter(Notification.id == notification_id).first()
        if exists:
            raise HTTPException(status_code=403, detail="Notification is not yours")
        raise HTTPException(status_code=404, detail="Notification not found")
    _mark_read(db, n.id, user.id)
    db.commit()
    return notification_dict(n, {n.id})


# --------------------------------------------------------------------------
# Error shape: always {"detail": "..."} (incl. validation errors)
# --------------------------------------------------------------------------
from fastapi.exceptions import RequestValidationError  # noqa: E402


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    messages = []
    for err in exc.errors():
        field = ".".join(str(p) for p in err.get("loc", []) if p != "body")
        messages.append(f"{field}: {err.get('msg')}" if field else err.get("msg", "Invalid input"))
    return JSONResponse(status_code=422, content={"detail": "; ".join(messages)})

# --------------------------------------------------------------------------
# AI assistant (Gemini) + voice expense parsing
# --------------------------------------------------------------------------
def _gemini(prompt: str) -> str:
    key = os.getenv("GEMINI_API_KEY", "")
    if not key:
        raise HTTPException(status_code=503, detail="AI not configured yet")
    body = _json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode()
    last_err = None
    models = ["gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-3.5-flash"]
    try:
        req = urllib.request.Request(
            "https://generativelanguage.googleapis.com/v1beta/models?pageSize=100",
            headers={"x-goog-api-key": key})
        with urllib.request.urlopen(req, timeout=15) as resp:
            listed = _json.loads(resp.read().decode()).get("models", [])
        found = [m["name"].split("/")[-1] for m in listed
                 if "flash" in m.get("name", "")
                 and "generateContent" in m.get("supportedGenerationMethods", [])]
        if found:
            models = sorted(found, reverse=True)
        print("Gemini models:", models[:8], flush=True)
    except Exception as exc:
        print("Gemini list error:", str(exc)[:200], flush=True)
    for model in models[:5]:
        url = ("https://generativelanguage.googleapis.com/v1beta/models/"
               + model + ":generateContent")
        req = urllib.request.Request(url, data=body, headers={
            "Content-Type": "application/json", "x-goog-api-key": key})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = _json.loads(resp.read().decode())
            return data["candidates"][0]["content"]["parts"][0]["text"].strip()
        except urllib.error.HTTPError as exc:
            try:
                last_err = exc.read().decode()[:300]
            except Exception:
                last_err = str(exc)
            continue
        except Exception as exc:
            last_err = str(exc)[:300]
            continue
    print("Gemini error:", last_err, flush=True)
    raise HTTPException(status_code=502, detail="AI service busy. Try again.")


def _room_context(db, room_id):
    today = today_ist()
    start = date(today.year, today.month, 1)
    nxt = date(today.year + (today.month == 12), today.month % 12 + 1, 1)
    members = active_members(db, room_id)
    collected = _sum(db, Contribution, room_id, start, nxt)
    expenses = _expense_sum(db, room_id, start, nxt, "Room Fund")
    personal = _expense_sum(db, room_id, start, nxt, "Personal")
    recent = (db.query(Expense).filter(Expense.room_id == room_id)
              .order_by(Expense.date.desc(), Expense.id.desc()).limit(40).all())
    contribs = (db.query(Contribution).filter(Contribution.room_id == room_id,
                Contribution.date >= start, Contribution.date < nxt).all())
    names = {m.user_id: m.user.name for m in members}
    lines = [f"Room members: {', '.join(names.values())}",
             f"This month ({start:%B %Y}): collected Rs{collected:,.0f}, "
             f"room fund spent Rs{expenses:,.0f}, balance Rs{collected-expenses:,.0f} "
             f"(personal expenses Rs{personal:,.0f} do NOT reduce room balance)"]
    lines.append("Contributions this month: " + (
        ", ".join(f"{names.get(c.member_user_id,'?')} Rs{c.amount:,.0f}" for c in contribs) or "none"))
    lines.append("Recent expenses: " + (
        "; ".join(f"{e.date} {e.title} Rs{e.amount:,.0f} ({e.category.name if e.category else 'Other'}, {e.payment_source or 'Room Fund'}) by {names.get(e.purchased_by,'?')}"
                  for e in recent) or "none"))
    return "\n".join(lines)


@app.post("/api/ai/chat")
def ai_chat(payload: AiChatIn, user: User = Depends(get_current_user),
            db: Session = Depends(get_db)):
    membership = require_room(db, user)
    context = _room_context(db, membership.room_id)
    prompt = (
        "You are RoomMate AI, a friendly assistant for college roommates sharing "
        "a food fund in India. Answer using ONLY the room data below. Reply in "
        "the same language style as the user (Thanglish if they use Thanglish, "
        "Tamil if Tamil, English if English). Keep it short and clear, use Rs "
        "amounts. If data is missing, say so honestly.\n\n"
        f"ROOM DATA:\n{context}\n\nUSER ({user.name}): {payload.message}")
    return {"reply": _gemini(prompt)}


@app.post("/api/ai/parse-expense")
def ai_parse_expense(payload: AiExpenseIn, user: User = Depends(get_current_user),
                     db: Session = Depends(get_db)):
    require_room(db, user)
    cats = "Vegetables, Rice, Groceries, Chicken / Meat, Milk, Eggs, Cooking Oil, Gas Cylinder, Snacks, Other"
    prompt = (
        "Extract an expense from this spoken text (may be Tamil/Thanglish/English). "
        "Reply ONLY with JSON like {\"title\": \"Vegetables\", \"amount\": 150, "
        "\"category\": \"Vegetables\"} where category is one of: " + cats +
        ". Text: " + payload.text)
    raw = _gemini(prompt)
    allowed = {c.lower(): c for c in cats.split(", ")}
    try:
        start_i, end_i = raw.index("{"), raw.rindex("}") + 1
        data = _json.loads(raw[start_i:end_i])
        title = str(data["title"]).strip()[:100]
        amount = dec(data["amount"])
        category = allowed.get(str(data.get("category", "Other")).strip().lower(), "Other")
        if not title or amount <= 0 or amount > 100000:
            raise ValueError("invalid extracted expense")
        return {"title": title, "amount": money(amount), "category": category,
                "payment_source": "Room Fund", "needs_confirmation": True}
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=422, detail="Could not understand. Try: Vegetables 150 rupees")

# --------------------------------------------------------------------------
# Web Push notifications (automatic daily expense reminder)
# --------------------------------------------------------------------------
def _vapid_keys(db):
    import base64 as _b64
    row = db.query(AppSetting).filter(AppSetting.key == "vapid").first()
    if row:
        pub, priv = row.value.split("|")
        return pub, priv
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    key = ec.generate_private_key(ec.SECP256R1())
    priv_b = key.private_numbers().private_value.to_bytes(32, "big")
    pub_b = key.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    enc = lambda b: _b64.urlsafe_b64encode(b).rstrip(b"=").decode()
    pub, priv = enc(pub_b), enc(priv_b)
    db.add(AppSetting(key="vapid", value=f"{pub}|{priv}"))
    db.commit()
    return pub, priv


@app.get("/api/push/public-key")
def push_public_key(db: Session = Depends(get_db)):
    pub, _ = _vapid_keys(db)
    return {"public_key": pub}


@app.post("/api/push/subscribe")
def push_subscribe(payload: PushSubIn, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    sub = db.query(PushSubscription).filter(
        PushSubscription.endpoint == payload.endpoint).first()
    if sub:
        sub.user_id = user.id
        sub.p256dh = payload.keys.get("p256dh", "")
        sub.auth = payload.keys.get("auth", "")
    else:
        db.add(PushSubscription(user_id=user.id, endpoint=payload.endpoint,
                                p256dh=payload.keys.get("p256dh", ""),
                                auth=payload.keys.get("auth", "")))
    db.commit()
    return {"ok": True}


def _send_push(db, user_ids, title, body):
    from pywebpush import WebPushException, webpush
    _, priv = _vapid_keys(db)
    subs = (db.query(PushSubscription)
            .filter(PushSubscription.user_id.in_(user_ids)).all()) if user_ids else []
    sent = 0
    for sub in subs:
        try:
            webpush(subscription_info={
                        "endpoint": sub.endpoint,
                        "keys": {"p256dh": sub.p256dh, "auth": sub.auth}},
                    data=_json.dumps({"title": title, "body": body, "url": "/expenses"}),
                    vapid_private_key=priv,
                    vapid_claims={"sub": "mailto:rmarulbabu@gmail.com"})
            sent += 1
        except WebPushException as exc:
            if exc.response is not None and exc.response.status_code in (404, 410):
                db.delete(sub)
        except Exception:
            pass
    db.commit()
    return sent


@app.post("/api/push/daily-check")
def push_daily_check(request: Request, db: Session = Depends(get_db)):
    cron_secret = os.getenv("PUSH_CRON_SECRET", "")
    if cron_secret:
        provided = request.headers.get("X-Cron-Secret", "")
        if not secrets.compare_digest(provided, cron_secret):
            raise HTTPException(status_code=401, detail="Invalid cron secret")
    """Called by a daily scheduler: if a room added no expense today,
    push a reminder to all its members (once per day per room)."""
    current_ist = now_ist()
    today = current_ist.date()  # IST
    sent_total, rooms_notified = 0, 0
    for room in db.query(Room).all():
        has_expense = (db.query(Expense)
                       .filter(Expense.room_id == room.id, Expense.date == today)
                       .first())
        if has_expense:
            continue
        dedupe = f"push-reminder-{room.id}-{today.isoformat()}-{current_ist.hour}"  # once per time slot
        if db.query(Notification).filter(Notification.dedupe_key == dedupe).first():
            continue
        members = active_members(db, room.id)
        if not members:
            continue
        db.add(Notification(room_id=room.id, type="expense_reminder",
                            title="Innaiku expense add pannala!",
                            message="Today expense add pannala. RoomMate la add pannunga.",
                            dedupe_key=dedupe))
        db.commit()
        sent_total += _send_push(
            db, [m.user_id for m in members],
            "RoomMate — Innaiku expense add pannala! 🧾",
            "Today oda food expense innum add pannala. Tap panni add pannunga.")
        rooms_notified += 1
    return {"rooms_notified": rooms_notified, "push_sent": sent_total}

