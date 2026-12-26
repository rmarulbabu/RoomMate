"""SQLAlchemy models for RoomMate — Smart Food & Expense Tracker.

Normalized schema: users, rooms, room_members, monthly_budgets,
contributions, expense_categories, expenses, cooking_schedules,
notifications. Money columns are NUMERIC(12, 2); the API serializes
them as JSON numbers.
"""
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from database import Base


def _now():
    return datetime.now(timezone.utc)


class TimestampMixin:
    created_at = Column(DateTime, default=_now, nullable=False)
    updated_at = Column(DateTime, default=_now, onupdate=_now, nullable=False)


class User(Base, TimestampMixin):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    email = Column(String(255), unique=True, index=True, nullable=False)
    phone = Column(String(20), nullable=True)
    password_hash = Column(String(255), nullable=False)

    memberships = relationship("RoomMember", back_populates="user")


class Room(Base, TimestampMixin):
    __tablename__ = "rooms"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False)
    invite_code = Column(String(16), unique=True, index=True, nullable=False)
    default_contribution = Column(Numeric(12, 2), nullable=False, default=0)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)

    members = relationship("RoomMember", back_populates="room")


class RoomMember(Base, TimestampMixin):
    __tablename__ = "room_members"
    __table_args__ = (UniqueConstraint("room_id", "user_id", name="uq_room_member"),)

    id = Column(Integer, primary_key=True, index=True)
    room_id = Column(Integer, ForeignKey("rooms.id"), index=True, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    role = Column(String(20), nullable=False, default="member")  # admin | member
    # NULL = use the room's default_contribution.
    monthly_contribution = Column(Numeric(12, 2), nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
    joined_at = Column(DateTime, default=_now, nullable=False)

    room = relationship("Room", back_populates="members")
    user = relationship("User", back_populates="memberships")

    @property
    def effective_contribution(self) -> Decimal:
        if self.monthly_contribution is not None:
            return Decimal(str(self.monthly_contribution))
        return Decimal(str(self.room.default_contribution or 0))


class MonthlyBudget(Base, TimestampMixin):
    __tablename__ = "monthly_budgets"
    __table_args__ = (UniqueConstraint("room_id", "month", name="uq_room_month_budget"),)

    id = Column(Integer, primary_key=True, index=True)
    room_id = Column(Integer, ForeignKey("rooms.id"), index=True, nullable=False)
    month = Column(String(7), index=True, nullable=False)  # YYYY-MM
    expected_total = Column(Numeric(12, 2), nullable=False, default=0)


class Contribution(Base, TimestampMixin):
    __tablename__ = "contributions"
    __table_args__ = (Index("ix_contrib_room_date", "room_id", "date"),)

    id = Column(Integer, primary_key=True, index=True)
    room_id = Column(Integer, ForeignKey("rooms.id"), index=True, nullable=False)
    member_user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    amount = Column(Numeric(12, 2), nullable=False)
    date = Column(Date, index=True, nullable=False)
    method = Column(String(30), nullable=False, default="Cash")  # Cash | UPI | Bank Transfer
    reference = Column(String(120), nullable=True)
    notes = Column(Text, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)

    member = relationship("User", foreign_keys=[member_user_id])


class ExpenseCategory(Base, TimestampMixin):
    __tablename__ = "expense_categories"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(80), unique=True, index=True, nullable=False)


class Expense(Base, TimestampMixin):
    __tablename__ = "expenses"
    __table_args__ = (Index("ix_expense_room_date", "room_id", "date"),)

    id = Column(Integer, primary_key=True, index=True)
    room_id = Column(Integer, ForeignKey("rooms.id"), index=True, nullable=False)
    title = Column(String(200), nullable=False)
    amount = Column(Numeric(12, 2), nullable=False)
    category_id = Column(Integer, ForeignKey("expense_categories.id"), index=True, nullable=False)
    date = Column(Date, index=True, nullable=False)
    purchased_by = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    payment_source = Column(String(60), nullable=True, default="Room Fund")
    description = Column(Text, nullable=True)
    bill_image_url = Column(String(500), nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)

    category = relationship("ExpenseCategory")
    purchaser = relationship("User", foreign_keys=[purchased_by])


class CookingSchedule(Base, TimestampMixin):
    __tablename__ = "cooking_schedules"
    __table_args__ = (
        UniqueConstraint("room_id", "day_of_week", "meal", name="uq_cooking_slot"),
    )

    id = Column(Integer, primary_key=True, index=True)
    room_id = Column(Integer, ForeignKey("rooms.id"), index=True, nullable=False)
    day_of_week = Column(Integer, nullable=False)  # 0=Monday ... 6=Sunday
    meal = Column(String(20), nullable=False)  # breakfast | lunch | dinner
    member_user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)

    member = relationship("User", foreign_keys=[member_user_id])


class Notification(Base, TimestampMixin):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True)
    room_id = Column(Integer, ForeignKey("rooms.id"), index=True, nullable=False)
    # NULL = room-wide notification (visible to every active member).
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=True)
    type = Column(String(50), index=True, nullable=False)
    title = Column(String(200), nullable=False)
    message = Column(Text, nullable=False)
    is_read = Column(Boolean, nullable=False, default=False)
    # Prevents duplicate generated notifications (e.g. contribution-due
    # for the same member+month, low-balance for the same day).
    dedupe_key = Column(String(160), unique=True, index=True, nullable=True)


class PushSubscription(Base, TimestampMixin):
    __tablename__ = "push_subscriptions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    endpoint = Column(String(500), unique=True, index=True, nullable=False)
    p256dh = Column(String(255), nullable=False)
    auth = Column(String(255), nullable=False)


class AppSetting(Base, TimestampMixin):
    __tablename__ = "app_settings"

    id = Column(Integer, primary_key=True, index=True)
    key = Column(String(100), unique=True, index=True, nullable=False)
    value = Column(Text, nullable=False)


class MonthlyMemberSnapshot(Base, TimestampMixin):
    """Frozen per-member expected contribution for a month.

    Written/synced only for the current (or a future) month. Past months
    are read from these rows and never rewritten, so changing members or
    contribution amounts cannot alter historical reports.
    """
    __tablename__ = "monthly_member_snapshots"
    __table_args__ = (
        UniqueConstraint("room_id", "month", "user_id", name="uq_snapshot_room_month_user"),
        Index("ix_snapshot_room_month", "room_id", "month"),
    )

    id = Column(Integer, primary_key=True, index=True)
    room_id = Column(Integer, ForeignKey("rooms.id"), index=True, nullable=False)
    month = Column(String(7), index=True, nullable=False)  # YYYY-MM
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    member_name = Column(String(100), nullable=False, default="")
    expected_amount = Column(Numeric(12, 2), nullable=False, default=0)

    user = relationship("User")


class ShoppingItem(Base, TimestampMixin):
    __tablename__ = "shopping_items"
    __table_args__ = (Index("ix_shopping_room_status", "room_id", "status"),)

    id = Column(Integer, primary_key=True, index=True)
    room_id = Column(Integer, ForeignKey("rooms.id"), index=True, nullable=False)
    item = Column(String(200), nullable=False)
    quantity = Column(String(60), nullable=True)
    estimated_price = Column(Numeric(12, 2), nullable=True)
    status = Column(String(20), nullable=False, default="pending")  # pending | bought
    added_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    bought_by = Column(Integer, ForeignKey("users.id"), nullable=True)

    adder = relationship("User", foreign_keys=[added_by])
    buyer = relationship("User", foreign_keys=[bought_by])


class NotificationRead(Base, TimestampMixin):
    """Per-user read state (room-wide notifications are shared rows)."""
    __tablename__ = "notification_reads"
    __table_args__ = (
        UniqueConstraint("notification_id", "user_id", name="uq_notif_read_user"),
    )

    id = Column(Integer, primary_key=True, index=True)
    notification_id = Column(Integer, ForeignKey("notifications.id"), index=True, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)


class EmailOtp(Base):
    """Email verification code (hashed) for registration.

    Only the newest row per (email, purpose) is valid: sending a new
    code deletes older rows, and a successful registration deletes the
    row. ``expires_at``/``created_at`` are naive UTC datetimes.
    """
    __tablename__ = "email_otps"
    __table_args__ = (Index("ix_email_otp_email_purpose", "email", "purpose"),)

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), index=True, nullable=False)
    code_hash = Column(String(128), nullable=False)
    purpose = Column(String(30), nullable=False, default="register")
    expires_at = Column(DateTime, nullable=False)
    attempts = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, default=_now, nullable=False)
