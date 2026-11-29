import hashlib
import hmac
import json
import os
import tempfile

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Point DB to a clean temporary SQLite file for isolated integration tests
_TMP_DB = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_TMP_DB.close()
os.environ["DATABASE_URL"] = f"sqlite:///{_TMP_DB.name}"
os.environ["ENVIRONMENT"] = "development"
os.environ["JWT_SECRET_KEY"] = "test-jwt-secret-key-at-least-32-chars"
os.environ["JWT_REFRESH_SECRET_KEY"] = "test-refresh-secret-key-at-least-32-chars"

from backend.app.database import Base, get_db  # noqa: E402
from backend.app.main import app  # noqa: E402
from backend.app.services.razorpay_service import generate_razorpay_signature  # noqa: E402
from backend.app.services.seed_service import seed_initial_data  # noqa: E402
from backend.app.config import settings  # noqa: E402

test_engine = create_engine(f"sqlite:///{_TMP_DB.name}", connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db


@pytest.fixture(scope="module", autouse=True)
def setup_database():
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    db = TestingSessionLocal()
    try:
        seed_initial_data(db)
    finally:
        db.close()
    yield
    Base.metadata.drop_all(bind=test_engine)
    if os.path.exists(_TMP_DB.name):
        os.remove(_TMP_DB.name)


client = TestClient(app)


def _login(email: str, password: str) -> dict:
    resp = client.post("/api/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_registration_otp_and_login_flow():
    # Register new learner
    reg = client.post(
        "/api/auth/register",
        json={
            "full_name": "Samira Patel",
            "email": "samira@example.com",
            "password": "Password123",
            "role": "learner",
        },
    )
    assert reg.status_code == 201
    otp = reg.json()["dev_otp_preview"]
    assert len(otp) == 6

    # Unverified login must fail
    unverified = client.post(
        "/api/auth/login",
        json={"email": "samira@example.com", "password": "Password123"},
    )
    assert unverified.status_code == 403

    # Wrong OTP increments attempts
    bad_otp = client.post(
        "/api/auth/verify-email",
        json={"email": "samira@example.com", "otp_code": "000000" if otp != "000000" else "111111"},
    )
    assert bad_otp.status_code == 400

    # Valid OTP activates account
    ok_otp = client.post(
        "/api/auth/verify-email",
        json={"email": "samira@example.com", "otp_code": otp},
    )
    assert ok_otp.status_code == 200

    # Unauthenticated session hydration returns 200 authenticated=false (zero console 401 noise)
    anon_session = client.get("/api/auth/session", headers={"X-Requested-With": "XMLHttpRequest"})
    assert anon_session.status_code == 200
    assert anon_session.json()["authenticated"] is False

    # Login now succeeds
    tokens = _login("samira@example.com", "Password123")
    assert tokens["user"]["role"] == "learner"
    assert tokens["access_token"]

    # Authenticated session hydration via HttpOnly cookie returns authenticated=true
    auth_session = client.get("/api/auth/session", headers={"X-Requested-With": "XMLHttpRequest"})
    assert auth_session.status_code == 200
    assert auth_session.json()["authenticated"] is True
    assert auth_session.json()["access_token"]

    # Profile update ignores any attempt to escalate role
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    prof = client.put(
        "/api/users/me",
        headers=headers,
        json={"full_name": "Samira Patel Updated", "role": "instructor"},
    )
    assert prof.status_code == 200
    assert prof.json()["role"] == "learner"


def test_rbac_instructor_ownership_and_course_lifecycle():
    learner_auth = _login("alex.rivera@codecraft.academy", "Learner123!")
    learner_headers = {"Authorization": f"Bearer {learner_auth['access_token']}"}

    # Learner cannot create courses
    forbidden_create = client.post(
        "/api/courses",
        headers=learner_headers,
        json={
            "title": "Unauthorized Course",
            "short_description": "Learners cannot create courses.",
            "detailed_description": "This should be blocked by RBAC on the backend.",
            "category": "Python",
            "difficulty": "beginner",
            "price": 500,
        },
    )
    assert forbidden_create.status_code == 403

    # Instructor Elena creates a draft course, adds module + lesson, publishes
    elena_auth = _login("elena.vance@codecraft.academy", "Instructor123!")
    elena_headers = {"Authorization": f"Bearer {elena_auth['access_token']}"}

    created = client.post(
        "/api/courses",
        headers=elena_headers,
        json={
            "title": "Testing FastAPI Systems",
            "short_description": "Comprehensive integration testing with Pytest and SQLAlchemy.",
            "detailed_description": "Learn fixtures, dependency overrides, transaction rollbacks, and webhook testing.",
            "category": "Python",
            "difficulty": "intermediate",
            "price": 799,
            "duration_minutes": 45,
            "learning_objectives": ["Write clean pytest fixtures"],
            "prerequisites": ["Basic FastAPI"],
        },
    )
    assert created.status_code == 201
    course_id = created.json()["course_id"]

    # Other instructor (Marcus) cannot edit or publish Elena's course
    marcus_auth = _login("marcus.chen@codecraft.academy", "Instructor123!")
    marcus_headers = {"Authorization": f"Bearer {marcus_auth['access_token']}"}
    marcus_edit = client.put(
        f"/api/courses/{course_id}",
        headers=marcus_headers,
        json={"title": "Hijacked Course Title"},
    )
    assert marcus_edit.status_code == 403

    # Add module and lesson as Elena
    mod_resp = client.post(
        f"/api/courses/{course_id}/modules",
        headers=elena_headers,
        json={"title": "Pytest Fixtures"},
    )
    assert mod_resp.status_code == 201
    mod_id = mod_resp.json()["id"]

    les_resp = client.post(
        f"/api/modules/{mod_id}/lessons",
        headers=elena_headers,
        json={
            "title": "Overriding Database Dependencies",
            "description": "Isolate test databases cleanly.",
            "notes": "## Test Overrides\nUse `app.dependency_overrides[get_db]`.",
            "duration_minutes": 20,
            "is_free_preview": True,
        },
    )
    assert les_resp.status_code == 201

    pub = client.patch(
        f"/api/courses/{course_id}/publish",
        headers=elena_headers,
        json={"status": "published"},
    )
    assert pub.status_code == 200
    assert pub.json()["status"] == "published"


def test_razorpay_payment_verification_webhook_progress_and_review():
    learner_auth = _login("samira@example.com", "Password123")
    headers = {"Authorization": f"Bearer {learner_auth['access_token']}"}

    # Find a paid course from public catalog
    catalog = client.get("/api/courses?price_type=paid").json()["courses"]
    assert len(catalog) > 0
    paid_course = catalog[0]
    course_id = paid_course["id"]

    # Unenrolled learner cannot review paid course
    bad_review = client.post(
        f"/api/courses/{course_id}/reviews",
        headers=headers,
        json={"rating": 5, "comment": "Not enrolled yet!"},
    )
    assert bad_review.status_code == 403

    # Create order
    order_resp = client.post(
        "/api/payments/create-order",
        headers=headers,
        json={"course_id": course_id},
    )
    assert order_resp.status_code == 200
    order_data = order_resp.json()
    order_id = order_data["order_id"]

    # Bad signature must fail and NOT create enrollment
    bad_verify = client.post(
        "/api/payments/verify",
        headers=headers,
        json={
            "razorpay_order_id": order_id,
            "razorpay_payment_id": "pay_forged_123",
            "razorpay_signature": "0" * 64,
        },
    )
    assert bad_verify.status_code == 400

    # New order + valid server-signed verification succeeds
    order_resp2 = client.post(
        "/api/payments/create-order",
        headers=headers,
        json={"course_id": course_id},
    )
    assert order_resp2.status_code == 200
    order_id2 = order_resp2.json()["order_id"]

    creds = client.post(
        "/api/payments/test-complete",
        headers=headers,
        json={"razorpay_order_id": order_id2},
    )
    assert creds.status_code == 200

    ok_verify = client.post("/api/payments/verify", headers=headers, json=creds.json())
    assert ok_verify.status_code == 200
    assert ok_verify.json()["course_id"] == course_id

    # Duplicate order creation for already enrolled course is blocked
    dup_order = client.post(
        "/api/payments/create-order",
        headers=headers,
        json={"course_id": course_id},
    )
    assert dup_order.status_code == 409

    # Mark lesson complete and verify progress
    detail = client.get(f"/api/courses/{course_id}", headers=headers).json()
    first_lesson_id = detail["modules"][0]["lessons"][0]["id"]
    prog = client.post(
        f"/api/lessons/{first_lesson_id}/complete",
        headers=headers,
        json={"completed": True},
    )
    assert prog.status_code == 200
    assert prog.json()["completed_lessons"] == 1

    # Submit review after enrollment
    ok_review = client.post(
        f"/api/courses/{course_id}/reviews",
        headers=headers,
        json={"rating": 5, "comment": "Very well structured curriculum and practical examples."},
    )
    assert ok_review.status_code == 201

    # Webhook signature verification test
    webhook_payload = json.dumps(
        {
            "event": "payment.captured",
            "payload": {"payment": {"entity": {"order_id": order_id2, "id": creds.json()["razorpay_payment_id"]}}},
        }
    ).encode("utf-8")
    wh_sig = hmac.new(
        settings.effective_webhook_secret.encode("utf-8"),
        webhook_payload,
        hashlib.sha256,
    ).hexdigest()
    wh_resp = client.post(
        "/api/payments/webhook",
        content=webhook_payload,
        headers={"X-Razorpay-Signature": wh_sig, "Content-Type": "application/json"},
    )
    assert wh_resp.status_code == 200
    assert wh_resp.json()["status"] == "processed"
