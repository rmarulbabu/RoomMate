"""RoomMate – Smart Food & Expense Tracker (backend API).

Run:  uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}
Docs: http://localhost:8000/docs

Base path for the API is /api; errors are {"detail": "..."}.
Auth is a Bearer JWT from POST /api/auth/register or /api/auth/login.
"""
import logging
import os
import secrets
import urllib.parse
import urllib.request
import json as _json
import re
import secrets
import string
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
    AppSetting,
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


# --------------------------------------------------------------------------
# Request schemas
# --------------------------------------------------------------------------
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str
    password: str = Field(min_length=6, max_length=128)
    phone: Optional[str] = Field(default=None, max_length=20)

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        v = v.strip().lower()
        if not _EMAIL_RE.match(v):
            raise ValueError("Invalid email address")
        return v

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Name is required")
        return v


class PushSubIn(BaseModel):
    endpoint: str
    keys: dict


class AiChatIn(BaseModel):
    message: str


class AiExpenseIn(BaseModel):
    text: str


class GoogleIn(BaseModel):
    credential: str


class LoginIn(BaseModel):
    email: str
    password: str

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        return v.strip().lower()


class RoomCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    default_contribution: float = Field(default=0, ge=0)


class RoomJoinIn(BaseModel):
    invite_code: str = Field(min_length=1, max_length=16)


class RoomPatchIn(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    default_contribution: Optional[float] = Field(default=None, ge=0)


class AddMemberIn(BaseModel):
    email: str

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        return v.strip().lower()


class MemberPatchIn(BaseModel):
    # Explicit null resets the override back to the room default.
    monthly_contribution: Optional[float] = Field(default=None, ge=0)


class ContributionIn(BaseModel):
    member_user_id: Optional[int] = None
    amount: float = Field(gt=0)
    date: date
    method: str = "Cash"
    reference: Optional[str] = Field(default=None, max_length=120)
    notes: Optional[str] = None

    @field_validator("method")
    @classmethod
    def _method(cls, v: str) -> str:
        if v not in PAYMENT_METHODS:
            raise ValueError(f"method must be one of {', '.join(PAYMENT_METHODS)}")
        return v


class ContributionPatchIn(BaseModel):
    member_user_id: Optional[int] = None
    amount: Optional[float] = Field(default=None, gt=0)
    date: Optional[date] = None
    method: Optional[str] = None
    reference: Optional[str] = Field(default=None, max_length=120)
    notes: Optional[str] = None

    @field_validator("method")
    @classmethod
    def _method(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in PAYMENT_METHODS:
            raise ValueError(f"method must be one of {', '.join(PAYMENT_METHODS)}")
        return v


class ExpenseIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    amount: float = Field(gt=0)
    category: str = Field(min_length=1, max_length=80)
    date: date
    purchased_by: Optional[int] = None
    payment_source: Optional[str] = Field(default="Room Fund", max_length=60)
    description: Optional[str] = None
    bill_image_url: Optional[str] = Field(default=None, max_length=500)


class ExpensePatchIn(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    amount: Optional[float] = Field(default=None, gt=0)
    category: Optional[str] = Field(default=None, min_length=1, max_length=80)
    date: Optional[date] = None
    purchased_by: Optional[int] = None
    payment_source: Optional[str] = Field(default=None, max_length=60)
    description: Optional[str] = None
    bill_image_url: Optional[str] = Field(default=None, max_length=500)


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
def money(value) -> float:
    return round(float(value or 0), 2)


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
        today = date.today()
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
         end: Optional[date] = None) -> float:
    q = db.query(func.coalesce(func.sum(model.amount), 0)).filter(model.room_id == room_id)
    if start is not None:
        q = q.filter(model.date >= start)
    if end is not None:
        q = q.filter(model.date < end)
    return money(q.scalar())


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
    today = date.today()
    label, start, nxt, _, _ = parse_month(f"{today.year:04d}-{today.month:02d}")
    changed = False
    for m in active_members(db, membership.room_id):
        expected = m.effective_contribution
        if expected <= 0:
            continue
        paid = money(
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


def upsert_budget(db: Session, room_id: int, month_label: str, expected: float) -> None:
    row = (
        db.query(MonthlyBudget)
        .filter(MonthlyBudget.room_id == room_id, MonthlyBudget.month == month_label)
        .first()
    )
    if row:
        row.expected_total = expected
    else:
        db.add(MonthlyBudget(room_id=room_id, month=month_label, expected_total=expected))
    db.commit()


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


@app.post("/api/auth/register", status_code=201)
def register(payload: RegisterIn, db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == payload.email).first():
        raise HTTPException(status_code=409, detail="Email already registered")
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
def login(payload: LoginIn, db: Session = Depends(get_db)):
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
        default_contribution=payload.default_contribution,
        created_by=user.id,
    )
    db.add(room)
    db.flush()
    db.add(RoomMember(room_id=room.id, user_id=user.id, role="admin", is_active=True))
    db.commit()
    db.refresh(room)
    return room_dict(room, role="admin")


@app.post("/api/rooms/join")
def join_room(payload: RoomJoinIn, user: User = Depends(get_current_user),
              db: Session = Depends(get_db)):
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
        room.default_contribution = payload.default_contribution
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
        target.monthly_contribution = payload.monthly_contribution  # null resets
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

    members = active_members(db, room_id)
    budget = money(sum(m.effective_contribution for m in members))
    upsert_budget(db, room_id, label, budget)

    collected = _sum(db, Contribution, room_id, start, nxt)
    expenses = _sum(db, Expense, room_id, start, nxt)
    balance = money(collected - expenses)

    prev_collected = _sum(db, Contribution, room_id, prev_start, start)
    prev_expenses = _sum(db, Expense, room_id, prev_start, start)
    carry_forward = money(
        _sum(db, Contribution, room_id, None, start)
        - _sum(db, Expense, room_id, None, start)
    )

    today = date.today()
    today_expenses = _sum(db, Expense, room_id, today, today + timedelta(days=1))

    member_status = []
    for m in members:
        expected = money(m.effective_contribution)
        paid = money(
            db.query(func.coalesce(func.sum(Contribution.amount), 0))
            .filter(
                Contribution.room_id == room_id,
                Contribution.member_user_id == m.user_id,
                Contribution.date >= start,
                Contribution.date < nxt,
            )
            .scalar()
        )
        if paid >= expected and expected > 0:
            status = "Paid"
        elif paid > 0:
            status = "Partially Paid"
        else:
            status = "Pending"
        member_status.append({
            "user_id": m.user_id,
            "name": m.user.name,
            "expected": expected,
            "paid": paid,
            "status": status,
        })

    if label == f"{today.year:04d}-{today.month:02d}":
        generate_contribution_due(db, membership)

    return {
        "month": label,
        "members_count": len(members),
        "monthly_budget": budget,
        "total_collected": collected,
        "total_expenses": expenses,
        "remaining_balance": balance,
        "pending_contributions": money(max(budget - collected, 0)),
        "today_expenses": today_expenses,
        "month_expenses": expenses,
        "carry_forward_balance": carry_forward,
        "previous_month": {
            "month": prev_label,
            "collected": prev_collected,
            "expenses": prev_expenses,
            "balance": money(prev_collected - prev_expenses),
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
        amount=payload.amount,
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
    filtered_total = money(sum(float(r.amount) for r in rows))

    today = date.today()
    week_start = today - timedelta(days=today.weekday())  # Monday
    totals = {
        "today": _sum(db, Expense, room_id, today, today + timedelta(days=1)),
        "week": _sum(db, Expense, room_id, week_start, week_start + timedelta(days=7)),
        "month": _sum(db, Expense, room_id, m_start, m_next),
        "filtered_total": filtered_total,
    }
    return {"items": [expense_dict(e) for e in rows], "totals": totals}


@app.post("/api/expenses", status_code=201)
def create_expense(payload: ExpenseIn, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    membership = require_room(db, user)
    purchased_by = payload.purchased_by or user.id
    purchaser = require_room_member(db, membership.room_id, purchased_by)
    category = get_or_create_category(db, payload.category)
    expense = Expense(
        room_id=membership.room_id,
        title=payload.title.strip(),
        amount=payload.amount,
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
    balance = money(
        _sum(db, Contribution, membership.room_id, start, nxt)
        - _sum(db, Expense, membership.room_id, start, nxt)
    )
    if balance < LOW_BALANCE_THRESHOLD:
        notify(
            db, membership.room_id, None, "low_balance", "Low balance",
            f"Room balance for {label} is ₹{balance:,.0f}. "
            "Consider collecting contributions.",
            dedupe_key=f"low_balance:{membership.room_id}:{date.today().isoformat()}",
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
        require_room_member(db, membership.room_id, data["purchased_by"])
    for field, value in data.items():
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
    label, start, nxt, _, prev_start = parse_month(month)

    daily_rows = (
        db.query(Expense.date, func.coalesce(func.sum(Expense.amount), 0))
        .filter(Expense.room_id == room_id,
                Expense.date >= start, Expense.date < nxt)
        .group_by(Expense.date)
        .order_by(Expense.date)
        .all()
    )
    category_rows = (
        db.query(ExpenseCategory.name, func.coalesce(func.sum(Expense.amount), 0))
        .join(Expense, Expense.category_id == ExpenseCategory.id)
        .filter(Expense.room_id == room_id,
                Expense.date >= start, Expense.date < nxt)
        .group_by(ExpenseCategory.name)
        .order_by(func.sum(Expense.amount).desc())
        .all()
    )
    member_rows = (
        db.query(User.name, func.coalesce(func.sum(Contribution.amount), 0))
        .join(Contribution, Contribution.member_user_id == User.id)
        .filter(Contribution.room_id == room_id,
                Contribution.date >= start, Contribution.date < nxt)
        .group_by(User.id, User.name)
        .order_by(func.sum(Contribution.amount).desc())
        .all()
    )

    budget = money(sum(m.effective_contribution for m in active_members(db, room_id)))
    upsert_budget(db, room_id, label, budget)
    collected = _sum(db, Contribution, room_id, start, nxt)
    spent = _sum(db, Expense, room_id, start, nxt)

    return {
        "daily": [{"date": d.isoformat(), "total": money(t)} for d, t in daily_rows],
        "by_category": [{"category": c, "total": money(t)} for c, t in category_rows],
        "by_member_contributions": [
            {"name": n, "total": money(t)} for n, t in member_rows
        ],
        "budget_vs_spending": {
            "budget": budget,
            "collected": collected,
            "spent": spent,
        },
        "previous_month_comparison": {
            "current": {"collected": collected, "expenses": spent},
            "previous": {
                "collected": _sum(db, Contribution, room_id, prev_start, start),
                "expenses": _sum(db, Expense, room_id, prev_start, start),
            },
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
# Notifications
# --------------------------------------------------------------------------
def notification_dict(n: Notification) -> dict:
    return {
        "id": n.id,
        "room_id": n.room_id,
        "user_id": n.user_id,
        "type": n.type,
        "title": n.title,
        "message": n.message,
        "is_read": bool(n.is_read),
        "created_at": n.created_at.isoformat() if n.created_at else None,
    }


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
    return [notification_dict(n) for n in rows]


@app.post("/api/notifications/read-all")
def read_all_notifications(user: User = Depends(get_current_user),
                           db: Session = Depends(get_db)):
    membership = require_room(db, user)
    updated = (
        _visible_notifications(db, membership, user)
        .filter(Notification.is_read.is_(False))
        .update({Notification.is_read: True}, synchronize_session=False)
    )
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
    n.is_read = True
    db.commit()
    db.refresh(n)
    return notification_dict(n)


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
    today = date.today()
    start = date(today.year, today.month, 1)
    nxt = date(today.year + (today.month == 12), today.month % 12 + 1, 1)
    members = active_members(db, room_id)
    collected = _sum(db, Contribution, room_id, start, nxt)
    expenses = _sum(db, Expense, room_id, start, nxt)
    recent = (db.query(Expense).filter(Expense.room_id == room_id)
              .order_by(Expense.date.desc(), Expense.id.desc()).limit(40).all())
    contribs = (db.query(Contribution).filter(Contribution.room_id == room_id,
                Contribution.date >= start, Contribution.date < nxt).all())
    names = {m.user_id: m.user.name for m in members}
    lines = [f"Room members: {', '.join(names.values())}",
             f"This month ({start:%B %Y}): collected Rs{collected:,.0f}, "
             f"spent Rs{expenses:,.0f}, balance Rs{collected-expenses:,.0f}"]
    lines.append("Contributions this month: " + (
        ", ".join(f"{names.get(c.member_user_id,'?')} Rs{c.amount:,.0f}" for c in contribs) or "none"))
    lines.append("Recent expenses: " + (
        "; ".join(f"{e.date} {e.title} Rs{e.amount:,.0f} ({e.category}) by {names.get(e.purchased_by,'?')}"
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
    try:
        start_i, end_i = raw.index("{"), raw.rindex("}") + 1
        data = _json.loads(raw[start_i:end_i])
        return {"title": str(data["title"])[:100], "amount": float(data["amount"]),
                "category": str(data.get("category", "Other"))}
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
def push_daily_check(db: Session = Depends(get_db)):
    """Called by a daily scheduler: if a room added no expense today,
    push a reminder to all its members (once per day per room)."""
    from datetime import timezone as _tz
    now_ist = datetime.now(_tz(timedelta(hours=5, minutes=30)))
    today = now_ist.date()  # IST
    sent_total, rooms_notified = 0, 0
    for room in db.query(Room).all():
        has_expense = (db.query(Expense)
                       .filter(Expense.room_id == room.id, Expense.date == today)
                       .first())
        if has_expense:
            continue
        dedupe = f"push-reminder-{room.id}-{today.isoformat()}-{now_ist.hour}"  # once per time slot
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

