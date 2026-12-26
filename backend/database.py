"""Database setup for RoomMate.

Default: SQLite (sqlite:///./roommate.db) — zero setup for local dev.
Production: set DATABASE_URL to a MySQL URL, e.g.
    mysql+pymysql://user:password@host:3306/roommate
"""
import os

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./roommate.db")

_connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=_connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

DEFAULT_CATEGORIES = [
    "Vegetables",
    "Rice",
    "Groceries",
    "Chicken / Meat",
    "Milk",
    "Eggs",
    "Cooking Oil",
    "Gas Cylinder",
    "Snacks",
    "Other",
]


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    """Create tables (if missing) and seed the default expense categories."""
    from models import ExpenseCategory  # local import to avoid a cycle

    # Additive only: creates missing tables, never alters/drops existing
    # ones. New indexes on existing tables are created check-first.
    Base.metadata.create_all(bind=engine)
    for table in Base.metadata.sorted_tables:
        for index in table.indexes:
            try:
                index.create(bind=engine, checkfirst=True)
            except Exception:
                pass  # index may already exist under another name
    db = SessionLocal()
    try:
        existing = {c.name for c in db.query(ExpenseCategory).all()}
        for name in DEFAULT_CATEGORIES:
            if name not in existing:
                db.add(ExpenseCategory(name=name))
        db.commit()
    finally:
        db.close()
