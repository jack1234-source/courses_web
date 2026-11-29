import json
import secrets

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session, joinedload

from backend.app.config import settings
from backend.app.database import get_db
from backend.app.dependencies.auth import require_learner
from backend.app.models.course import Course, CourseModule, CourseStatus
from backend.app.models.learning import Enrollment, Payment, PaymentStatus
from backend.app.models.user import User
from backend.app.schemas.payment import CreateOrderRequest, TestCheckoutActionRequest, VerifyPaymentRequest
from backend.app.services.razorpay_service import (
    create_gateway_order,
    generate_razorpay_signature,
    verify_razorpay_signature,
    verify_webhook_signature,
)

router = APIRouter(prefix="/api/payments", tags=["Payments (Razorpay)"])


def _first_lesson_id(course: Course) -> int | None:
    for m in sorted(course.modules, key=lambda x: x.display_order):
        lessons = sorted(m.lessons, key=lambda y: y.display_order)
        if lessons:
            return lessons[0].id
    return None


def _fulfill_enrollment_for_payment(payment: Payment, db: Session) -> Enrollment:
    existing = (
        db.query(Enrollment)
        .filter(Enrollment.user_id == payment.user_id, Enrollment.course_id == payment.course_id)
        .first()
    )
    if existing:
        if not existing.payment_id:
            existing.payment_id = payment.id
        return existing

    course = (
        db.query(Course)
        .options(joinedload(Course.modules).joinedload(CourseModule.lessons))
        .filter(Course.id == payment.course_id)
        .first()
    )
    enrollment = Enrollment(
        user_id=payment.user_id,
        course_id=payment.course_id,
        payment_id=payment.id,
        last_accessed_lesson_id=_first_lesson_id(course) if course else None,
    )
    db.add(enrollment)
    return enrollment


@router.post("/create-order")
def create_payment_order(
    payload: CreateOrderRequest,
    learner: User = Depends(require_learner),
    db: Session = Depends(get_db),
):
    course = db.query(Course).filter(Course.id == payload.course_id, Course.status == CourseStatus.PUBLISHED).first()
    if not course:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")

    if float(course.price) <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This course is free and does not require payment.",
        )

    existing_enrollment = (
        db.query(Enrollment)
        .filter(Enrollment.user_id == learner.id, Enrollment.course_id == course.id)
        .first()
    )
    if existing_enrollment:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You are already enrolled in this course.",
        )

    # Cancel stale CREATED orders for same user/course to prevent duplicate active checkouts
    db.query(Payment).filter(
        Payment.user_id == learner.id,
        Payment.course_id == course.id,
        Payment.status == PaymentStatus.CREATED,
    ).update({"status": PaymentStatus.CANCELLED, "failure_reason": "Replaced by newer order"})

    receipt = f"rcpt_c{course.id}_u{learner.id}_{secrets.token_hex(4)}"
    gateway_order = create_gateway_order(
        amount_inr=course.price,
        receipt=receipt,
        notes={"course_id": str(course.id), "user_id": str(learner.id)},
    )

    payment = Payment(
        user_id=learner.id,
        course_id=course.id,
        razorpay_order_id=gateway_order["order_id"],
        amount=course.price,
        currency=gateway_order["currency"],
        status=PaymentStatus.CREATED,
    )
    db.add(payment)
    db.commit()
    db.refresh(payment)

    return {
        "order_id": gateway_order["order_id"],
        "amount_paise": gateway_order["amount_paise"],
        "amount": float(course.price),
        "currency": gateway_order["currency"],
        "key_id": gateway_order["key_id"],
        "mode": gateway_order["mode"],
        "course_id": course.id,
        "course_title": course.title,
        "prefill": {
            "name": learner.full_name,
            "email": learner.email,
        },
    }


@router.post("/test-complete")
def test_mode_gateway_complete(
    payload: TestCheckoutActionRequest,
    learner: User = Depends(require_learner),
    db: Session = Depends(get_db),
):
    """
    Simulates Razorpay's client callback payload in local sandbox mode when live test keys
    are not configured. The server signs the order/payment IDs with the server-side secret
    and returns them so `/api/payments/verify` still performs full HMAC-SHA256 verification.
    """
    if settings.is_razorpay_live_configured:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Sandbox checkout helper is disabled when live Razorpay keys are configured.",
        )

    payment = (
        db.query(Payment)
        .filter(Payment.razorpay_order_id == payload.razorpay_order_id, Payment.user_id == learner.id)
        .first()
    )
    if not payment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment order not found.")
    if payment.status == PaymentStatus.SUCCESS:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Order already paid.")

    payment.status = PaymentStatus.PENDING
    db.commit()

    payment_id = f"pay_test_{secrets.token_hex(10)}"
    signature = generate_razorpay_signature(payment.razorpay_order_id, payment_id)
    return {
        "razorpay_order_id": payment.razorpay_order_id,
        "razorpay_payment_id": payment_id,
        "razorpay_signature": signature,
    }


@router.post("/test-fail")
def mark_payment_failed_or_cancelled(
    payload: TestCheckoutActionRequest,
    learner: User = Depends(require_learner),
    db: Session = Depends(get_db),
):
    payment = (
        db.query(Payment)
        .filter(Payment.razorpay_order_id == payload.razorpay_order_id, Payment.user_id == learner.id)
        .first()
    )
    if not payment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment order not found.")
    if payment.status == PaymentStatus.SUCCESS:
        return {"message": "Payment already succeeded.", "status": payment.status.value}

    reason_lower = payload.reason.lower()
    payment.status = PaymentStatus.CANCELLED if "cancel" in reason_lower else PaymentStatus.FAILED
    payment.failure_reason = payload.reason
    db.commit()
    return {"message": "Payment status updated.", "status": payment.status.value}


@router.post("/verify")
def verify_payment(
    payload: VerifyPaymentRequest,
    learner: User = Depends(require_learner),
    db: Session = Depends(get_db),
):
    payment = (
        db.query(Payment)
        .filter(
            Payment.razorpay_order_id == payload.razorpay_order_id,
            Payment.user_id == learner.id,
        )
        .first()
    )
    if not payment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment order not found.")

    if payment.status == PaymentStatus.SUCCESS:
        enrollment = _fulfill_enrollment_for_payment(payment, db)
        db.commit()
        return {
            "message": "Payment already verified and enrollment is active.",
            "course_id": payment.course_id,
            "enrollment_id": enrollment.id,
        }

    if not verify_razorpay_signature(
        payload.razorpay_order_id, payload.razorpay_payment_id, payload.razorpay_signature
    ):
        payment.status = PaymentStatus.FAILED
        payment.failure_reason = "Payment signature verification failed"
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Payment verification failed: invalid signature.",
        )

    # Atomic payment confirmation + enrollment creation
    try:
        payment.razorpay_payment_id = payload.razorpay_payment_id
        payment.razorpay_signature = payload.razorpay_signature
        payment.status = PaymentStatus.SUCCESS
        payment.failure_reason = None
        enrollment = _fulfill_enrollment_for_payment(payment, db)
        db.commit()
        db.refresh(enrollment)
    except Exception as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not finalize enrollment transaction.",
        ) from exc

    return {
        "message": "Payment verified and enrollment confirmed.",
        "course_id": payment.course_id,
        "enrollment_id": enrollment.id,
        "payment_id": payment.razorpay_payment_id,
    }


@router.post("/webhook")
async def razorpay_webhook(
    request: Request,
    x_razorpay_signature: str = Header(default=""),
    db: Session = Depends(get_db),
):
    raw_body = await request.body()
    if not verify_webhook_signature(raw_body, x_razorpay_signature):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid webhook signature.")

    try:
        event = json.loads(raw_body.decode("utf-8"))
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid webhook JSON payload.")

    event_name = event.get("event", "")
    payment_entity = (event.get("payload") or {}).get("payment", {}).get("entity", {})
    order_id = payment_entity.get("order_id")
    payment_id = payment_entity.get("id")

    if not order_id:
        return {"status": "ignored"}

    payment = db.query(Payment).filter(Payment.razorpay_order_id == order_id).first()
    if not payment:
        return {"status": "order_not_found"}

    if event_name in {"payment.captured", "order.paid"}:
        if payment.status != PaymentStatus.SUCCESS:
            payment.status = PaymentStatus.SUCCESS
            if payment_id:
                payment.razorpay_payment_id = payment_id
            payment.failure_reason = None
            _fulfill_enrollment_for_payment(payment, db)
            db.commit()
    elif event_name == "payment.failed" and payment.status != PaymentStatus.SUCCESS:
        payment.status = PaymentStatus.FAILED
        payment.failure_reason = payment_entity.get("error_description") or "Payment failed at gateway"
        db.commit()

    return {"status": "processed"}
