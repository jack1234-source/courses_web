from pydantic import BaseModel, Field


class CreateOrderRequest(BaseModel):
    course_id: int = Field(..., ge=1)


class VerifyPaymentRequest(BaseModel):
    razorpay_order_id: str = Field(..., min_length=5, max_length=120)
    razorpay_payment_id: str = Field(..., min_length=5, max_length=120)
    razorpay_signature: str = Field(..., min_length=10, max_length=256)


class TestCheckoutActionRequest(BaseModel):
    razorpay_order_id: str = Field(..., min_length=5, max_length=120)
    reason: str = Field(default="Cancelled by learner", max_length=300)
