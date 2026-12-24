"""Seed demo data for RoomMate. Safe to run more than once.

Creates room "Room 204" (invite code DEMO204) with 4 users
(password demo1234 for all):
    arul@roommate.app    (admin)
    priya@roommate.app
    karthik@roommate.app
    meera@roommate.app   (contribution pending)

Current month: 3 x ₹2000 contributions (collected ₹6000 of ₹8000 budget),
expenses totalling ₹3500, and a sample cooking schedule.

Idempotent-ish: existing users/room/memberships are reused, and the
demo contributions/expenses are only inserted if the room has none.
To reset completely, delete roommate.db (SQLite) and run again.

Usage:  python seed.py
"""
from datetime import date

from database import SessionLocal, init_db
from main import hash_password
from models import (
    Contribution,
    CookingSchedule,
    Expense,
    ExpenseCategory,
    Room,
    RoomMember,
    User,
)

DEMO_USERS = [
    ("Arul", "arul@roommate.app", "9876543210", "admin"),
    ("Priya", "priya@roommate.app", "9876543211", "member"),
    ("Karthik", "karthik@roommate.app", "9876543212", "member"),
    ("Meera", "meera@roommate.app", "9876543213", "member"),
]


def get_or_create_user(db, name, email, phone):
    user = db.query(User).filter(User.email == email).first()
    if not user:
        user = User(name=name, email=email, phone=phone,
                    password_hash=hash_password("demo1234"))
        db.add(user)
        db.flush()
    return user


def seed():
    init_db()
    db = SessionLocal()
    try:
        users = {}
        for name, email, phone, _role in DEMO_USERS:
            users[email] = get_or_create_user(db, name, email, phone)

        room = db.query(Room).filter(Room.invite_code == "DEMO204").first()
        if not room:
            room = Room(
                name="Room 204",
                invite_code="DEMO204",
                default_contribution=2000,
                created_by=users["arul@roommate.app"].id,
            )
            db.add(room)
            db.flush()

        for _name, email, _phone, role in DEMO_USERS:
            user = users[email]
            member = (
                db.query(RoomMember)
                .filter(RoomMember.room_id == room.id,
                        RoomMember.user_id == user.id)
                .first()
            )
            if not member:
                db.add(RoomMember(room_id=room.id, user_id=user.id,
                                  role=role, is_active=True))
            else:
                member.is_active = True
                member.role = role
        db.flush()

        today = date.today()

        def this_month(day):
            return date(today.year, today.month, min(day, today.day))

        admin_id = users["arul@roommate.app"].id

        if not db.query(Contribution).filter(Contribution.room_id == room.id).first():
            for email, day, method in [
                ("arul@roommate.app", 1, "UPI"),
                ("priya@roommate.app", 2, "UPI"),
                ("karthik@roommate.app", 3, "Cash"),
                # meera@roommate.app intentionally pending
            ]:
                db.add(Contribution(
                    room_id=room.id,
                    member_user_id=users[email].id,
                    amount=2000,
                    date=this_month(day),
                    method=method,
                    notes="Monthly contribution",
                    created_by=admin_id,
                ))

        if not db.query(Expense).filter(Expense.room_id == room.id).first():
            categories = {c.name: c.id for c in db.query(ExpenseCategory).all()}
            demo_expenses = [
                # title, amount, category, day, buyer email, source
                ("Weekly vegetables", 450, "Vegetables", 2, "priya@roommate.app", "Room Fund"),
                ("Rice bag 10kg", 800, "Rice", 3, "arul@roommate.app", "Room Fund"),
                ("Monthly groceries", 950, "Groceries", 4, "karthik@roommate.app", "Room Fund"),
                ("Chicken for Sunday", 600, "Chicken / Meat", 5, "arul@roommate.app", "Room Fund"),
                ("Milk packets", 300, "Milk", 6, "meera@roommate.app", "Room Fund"),
                ("Cooking oil 5L", 400, "Cooking Oil", 7, "priya@roommate.app", "Room Fund"),
            ]  # total = 3500
            for title, amount, category, day, email, source in demo_expenses:
                buyer = users[email]
                db.add(Expense(
                    room_id=room.id,
                    title=title,
                    amount=amount,
                    category_id=categories[category],
                    date=this_month(day),
                    purchased_by=buyer.id,
                    payment_source=source,
                    created_by=buyer.id,
                ))

        schedule = [
            (0, "breakfast", "arul@roommate.app"),
            (0, "dinner", "priya@roommate.app"),
            (1, "breakfast", "karthik@roommate.app"),
            (1, "dinner", "meera@roommate.app"),
            (2, "breakfast", "priya@roommate.app"),
            (2, "dinner", "arul@roommate.app"),
            (3, "dinner", "karthik@roommate.app"),
            (4, "dinner", "meera@roommate.app"),
            (5, "lunch", "arul@roommate.app"),
            (6, "lunch", "priya@roommate.app"),
        ]
        for day_of_week, meal, email in schedule:
            exists = (
                db.query(CookingSchedule)
                .filter(CookingSchedule.room_id == room.id,
                        CookingSchedule.day_of_week == day_of_week,
                        CookingSchedule.meal == meal)
                .first()
            )
            if not exists:
                db.add(CookingSchedule(
                    room_id=room.id, day_of_week=day_of_week, meal=meal,
                    member_user_id=users[email].id,
                ))

        db.commit()
        print("Seed complete: Room 204 (invite DEMO204), 4 demo users, "
              "password demo1234 (arul@roommate.app is admin).")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
