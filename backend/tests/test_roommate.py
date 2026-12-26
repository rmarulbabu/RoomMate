"""RoomMate backend tests: financial rules + API permissions.

Run:  cd backend && python -m pytest tests/ -q
Uses a throwaway SQLite DB (env set before importing the app).
"""
import os
import sys
import tempfile
from datetime import date, timedelta

os.environ["DATABASE_URL"] = "sqlite:///" + os.path.join(
    tempfile.mkdtemp(prefix="roommate-test-"), "test.db")
os.environ.setdefault("JWT_SECRET", "test-secret-not-for-production-0123456789")
os.environ.pop("PUSH_CRON_SECRET", None)
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fastapi.testclient import TestClient  # noqa: E402
import main  # noqa: E402

client = TestClient(main.app)
TODAY = main.today_ist()
MONTH = f"{TODAY.year:04d}-{TODAY.month:02d}"
PREV = (TODAY.replace(day=1) - timedelta(days=1))
PREV_MONTH = f"{PREV.year:04d}-{PREV.month:02d}"


def register(email, name="User"):
    r = client.post("/api/auth/register",
                    json={"name": name, "email": email, "password": "pass1234"})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}, r.json()["user"]["id"]


def setup_room():
    admin_h, admin_id = register("admin@test.in", "Admin")
    r = client.post("/api/rooms", headers=admin_h,
                    json={"name": "Room 1", "default_contribution": 2000})
    assert r.status_code == 201, r.text
    code = r.json()["invite_code"]
    member_h, member_id = register("member@test.in", "Member")
    r = client.post("/api/rooms/join", headers=member_h, json={"invite_code": code})
    assert r.status_code == 200, r.text
    return admin_h, admin_id, member_h, member_id, code


CTX = {}


def test_setup_and_contributions():
    CTX.update(zip(("admin_h", "admin_id", "member_h", "member_id", "code"),
                   setup_room()))
    for h in (CTX["admin_h"], CTX["member_h"]):
        r = client.post("/api/contributions", headers=h, json={
            "amount": 2000, "date": TODAY.isoformat(), "method": "UPI"})
        assert r.status_code == 201, r.text


def test_personal_expense_does_not_reduce_balance():
    r = client.post("/api/expenses", headers=CTX["admin_h"], json={
        "title": "Vegetables", "amount": 500, "category": "Vegetables",
        "date": TODAY.isoformat(), "payment_source": "Room Fund"})
    assert r.status_code == 201, r.text
    r = client.post("/api/expenses", headers=CTX["member_h"], json={
        "title": "My snacks", "amount": 300, "category": "Snacks",
        "date": TODAY.isoformat(), "payment_source": "Personal"})
    assert r.status_code == 201, r.text
    d = client.get(f"/api/dashboard?month={MONTH}", headers=CTX["admin_h"]).json()
    assert d["total_collected"] == 4000
    assert d["room_fund_expenses"] == 500
    assert d["personal_expenses"] == 300
    assert d["remaining_balance"] == 3500  # 4000 - 500, personal excluded
    rep = client.get(f"/api/reports?month={MONTH}", headers=CTX["admin_h"]).json()
    assert rep["budget_vs_spending"]["balance"] == 3500
    assert rep["budget_vs_spending"]["personal_expenses"] == 300
    assert rep["fund_history"][-1]["balance_after"] == 3500
    summary = {m["name"]: m for m in rep["member_summary"]}
    assert summary["Member"]["personal_expenses"] == 300
    assert summary["Admin"]["room_fund_purchases"] == 500


def test_payment_source_validation():
    r = client.post("/api/expenses", headers=CTX["admin_h"], json={
        "title": "X", "amount": 10, "category": "Other",
        "date": TODAY.isoformat(), "payment_source": "Cash"})
    assert r.status_code == 422
    r = client.post("/api/expenses", headers=CTX["admin_h"], json={
        "title": "Tea", "amount": 20, "category": "Groceries",
        "date": TODAY.isoformat(), "payment_source": "personal"})
    assert r.status_code == 201 and r.json()["payment_source"] == "Personal"


def test_decimal_accuracy():
    for _ in range(3):
        r = client.post("/api/expenses", headers=CTX["admin_h"], json={
            "title": "Paise", "amount": 0.1, "category": "Other",
            "date": TODAY.isoformat(), "payment_source": "Personal"})
        assert r.status_code == 201
    d = client.get(f"/api/dashboard?month={MONTH}", headers=CTX["admin_h"]).json()
    assert d["personal_expenses"] == 320.3  # 300 + 20 + 0.30 exactly


def test_exempt_status_and_snapshot_history():
    # Zero-due member must be Exempt, not Pending.
    r = client.patch(f"/api/rooms/me/members/{CTX['member_id']}",
                     headers=CTX["admin_h"], json={"monthly_contribution": 0})
    assert r.status_code == 200, r.text
    d = client.get(f"/api/dashboard?month={MONTH}", headers=CTX["admin_h"]).json()
    status = {m["name"]: m["status"] for m in d["member_status"]}
    assert status["Member"] == "Exempt"
    assert status["Admin"] == "Paid"
    budget_before = d["monthly_budget"]
    # Viewing a past month must not rewrite it when amounts change later.
    past1 = client.get(f"/api/dashboard?month={PREV_MONTH}",
                       headers=CTX["admin_h"]).json()
    client.patch("/api/rooms/me", headers=CTX["admin_h"],
                 json={"default_contribution": 9999})
    past2 = client.get(f"/api/dashboard?month={PREV_MONTH}",
                       headers=CTX["admin_h"]).json()
    assert past1["monthly_budget"] == past2["monthly_budget"]
    # Restore for other tests.
    client.patch("/api/rooms/me", headers=CTX["admin_h"],
                 json={"default_contribution": 2000})
    client.patch(f"/api/rooms/me/members/{CTX['member_id']}",
                 headers=CTX["admin_h"], json={"monthly_contribution": None})
    assert budget_before == 2000  # admin 2000 + member exempt 0


def test_permissions():
    # Member cannot add contribution/expense for someone else.
    r = client.post("/api/contributions", headers=CTX["member_h"], json={
        "member_user_id": CTX["admin_id"], "amount": 100,
        "date": TODAY.isoformat(), "method": "Cash"})
    assert r.status_code == 403
    r = client.post("/api/expenses", headers=CTX["member_h"], json={
        "title": "Fake", "amount": 100, "category": "Other",
        "date": TODAY.isoformat(), "purchased_by": CTX["admin_id"]})
    assert r.status_code == 403
    # Member cannot change room settings.
    r = client.patch("/api/rooms/me", headers=CTX["member_h"],
                     json={"default_contribution": 1})
    assert r.status_code == 403
    # Outsider (own room) cannot touch this room's expense.
    out_h, _ = register("outsider@test.in", "Outsider")
    client.post("/api/rooms", headers=out_h,
                json={"name": "Other", "default_contribution": 100})
    exp = client.get(f"/api/expenses?month={MONTH}",
                     headers=CTX["admin_h"]).json()["items"][0]
    r = client.patch(f"/api/expenses/{exp['id']}", headers=out_h,
                     json={"amount": 1})
    assert r.status_code == 403
    r = client.delete(f"/api/expenses/{exp['id']}", headers=out_h)
    assert r.status_code == 403
    # Unauthenticated is rejected.
    assert client.get("/api/dashboard").status_code == 401


def test_weak_password_and_rate_limit_shape():
    r = client.post("/api/auth/register", json={
        "name": "Weak", "email": "weak@test.in", "password": "abcdefgh"})
    assert r.status_code == 422  # no digit
    r = client.post("/api/auth/register", json={
        "name": "Weak", "email": "weak2@test.in", "password": "abc123"})
    assert r.status_code == 422  # too short


def test_shopping_list():
    r = client.post("/api/shopping", headers=CTX["member_h"], json={
        "item": "Tomato", "quantity": "2 kg", "estimated_price": 80})
    assert r.status_code == 201, r.text
    item_id = r.json()["id"]
    r = client.patch(f"/api/shopping/{item_id}", headers=CTX["admin_h"],
                     json={"status": "bought"})
    assert r.status_code == 200 and r.json()["status"] == "bought"
    data = client.get("/api/shopping", headers=CTX["admin_h"]).json()
    assert data["pending_estimated_total"] == 0


def test_push_daily_check_secret(monkeypatch):
    monkeypatch.setenv("PUSH_CRON_SECRET", "s3cret-test")
    assert client.post("/api/push/daily-check").status_code == 401
    r = client.post("/api/push/daily-check", headers={"X-Cron-Secret": "s3cret-test"})
    assert r.status_code == 200, r.text
    monkeypatch.delenv("PUSH_CRON_SECRET")
    assert client.post("/api/push/daily-check").status_code == 200
