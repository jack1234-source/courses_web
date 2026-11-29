import hashlib
import hmac
import secrets
from decimal import Decimal
from typing import Any, Optional

import razorpay

from backend.app.config import settings


def get_razorpay_client() -> Optional[razorpay.Client]:
    if not settings.is_razorpay_live_configured:
        return None
    return razorpay.Client(auth=(settings.RAZORPAY_KEY_ID.strip(), settings.RAZORPAY_KEY_SECRET.strip()))


def create_gateway_order(amount_inr: Decimal, receipt: str, notes: dict[str, str]) -> dict[str, Any]:
    """Create a Razorpay order in paise using server-calculated database price."""
    amount_paise = int((amount_inr * Decimal("100")).quantize(Decimal("1")))
    client = get_razorpay_client()
    if client is not None:
        order = client.order.create(
            {
                "amount": amount_paise,
                "currency": "INR",
                "receipt": receipt,
                "notes": notes,
                "payment_capture": 1,
            }
        )
        return {
            "order_id": order["id"],
            "amount_paise": order["amount"],
            "currency": order["currency"],
            "key_id": settings.RAZORPAY_KEY_ID.strip(),
            "mode": "razorpay_test" if settings.RAZORPAY_KEY_ID.startswith("rzp_test_") else "razorpay_live",
        }

    # Built-in sandbox test-mode order when external Razorpay keys are unset
    simulated_order_id = f"order_test_{secrets.token_hex(10)}"
    return {
        "order_id": simulated_order_id,
        "amount_paise": amount_paise,
        "currency": "INR",
        "key_id": "rzp_test_sandbox",
        "mode": "sandbox_test",
    }


def generate_razorpay_signature(order_id: str, payment_id: str) -> str:
    payload = f"{order_id}|{payment_id}".encode("utf-8")
    secret = settings.effective_razorpay_secret.encode("utf-8")
    return hmac.new(secret, payload, hashlib.sha256).hexdigest()


def verify_razorpay_signature(order_id: str, payment_id: str, signature: str) -> bool:
    if not order_id or not payment_id or not signature:
        return False
    expected = generate_razorpay_signature(order_id, payment_id)
    return hmac.compare_digest(expected, signature)


def verify_webhook_signature(raw_body: bytes, received_signature: str) -> bool:
    if not received_signature:
        return False
    secret = settings.effective_webhook_secret.encode("utf-8")
    expected = hmac.new(secret, raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, received_signature)
