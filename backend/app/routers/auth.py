from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Body, Cookie, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from backend.app.config import settings
from backend.app.database import get_db
from backend.app.dependencies.auth import verify_cookie_request_origin
from backend.app.models.user import (
    EmailVerification,
    PasswordResetToken,
    RefreshToken,
    User,
)
from backend.app.schemas.auth import (
    AuthTokenResponse,
    ForgotPasswordRequest,
    LoginRequest,
    RefreshTokenRequest,
    RegisterRequest,
    ResendOtpRequest,
    ResetPasswordRequest,
    SessionStatusResponse,
    UserSummary,
    VerifyEmailRequest,
)
from backend.app.services.email_service import send_otp_email
from backend.app.utils.rate_limiter import enforce_rate_limit
from backend.app.utils.security import (
    create_access_token,
    create_refresh_token,
    decode_refresh_token,
    generate_otp_code,
    hash_password,
    hash_sensitive_token,
    verify_password,
    verify_sensitive_token,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def _as_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def _user_summary(user: User) -> UserSummary:
    return UserSummary(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        role=user.role.value,
        is_verified=user.is_verified,
        headline=user.headline,
        bio=user.bio,
        avatar_url=user.avatar_url,
        expertise=user.expertise,
    )


def _set_refresh_cookie(response: Response, request: Request, refresh_token: str) -> None:
    is_https = (
        request.headers.get("x-forwarded-proto", "").lower() == "https"
        or request.url.scheme == "https"
    )
    max_age = settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60
    if is_https:
        cookie_val = (
            f"cc_refresh_token={refresh_token}; Path=/api/auth; Max-Age={max_age}; "
            "HttpOnly; Secure; SameSite=None; Partitioned"
        )
    else:
        cookie_val = (
            f"cc_refresh_token={refresh_token}; Path=/api/auth; Max-Age={max_age}; "
            "HttpOnly; SameSite=Lax"
        )
    response.headers.append("Set-Cookie", cookie_val)


def _clear_refresh_cookie(response: Response, request: Request) -> None:
    is_https = (
        request.headers.get("x-forwarded-proto", "").lower() == "https"
        or request.url.scheme == "https"
    )
    if is_https:
        cookie_val = (
            "cc_refresh_token=; Path=/api/auth; Max-Age=0; "
            "HttpOnly; Secure; SameSite=None; Partitioned"
        )
    else:
        cookie_val = "cc_refresh_token=; Path=/api/auth; Max-Age=0; HttpOnly; SameSite=Lax"
    response.headers.append("Set-Cookie", cookie_val)


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    enforce_rate_limit(request, scope="register", limit=8, window_seconds=60, identifier=payload.email)
    email = payload.email.lower().strip()

    existing = db.query(User).filter(User.email == email).first()
    if existing:
        if existing.is_verified:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email address already exists.",
            )
        # Allow completing unverified account registration cleanly
        existing.full_name = payload.full_name
        existing.password_hash = hash_password(payload.password)
        existing.role = payload.role
        user = existing
    else:
        user = User(
            full_name=payload.full_name,
            email=email,
            password_hash=hash_password(payload.password),
            role=payload.role,
            is_verified=False,
            is_active=True,
        )
        db.add(user)
        db.flush()

    # Invalidate prior unused OTP records for this user
    db.query(EmailVerification).filter(
        EmailVerification.user_id == user.id,
        EmailVerification.is_used == False,  # noqa: E712
    ).update({"is_used": True})

    otp_code = generate_otp_code()
    now = datetime.now(timezone.utc)
    verification = EmailVerification(
        user_id=user.id,
        otp_hash=hash_sensitive_token(otp_code),
        expires_at=now + timedelta(minutes=settings.OTP_EXPIRY_MINUTES),
        attempts=0,
        is_used=False,
        last_sent_at=now,
    )
    db.add(verification)
    db.commit()

    dev_preview = send_otp_email(user.email, user.full_name, otp_code, purpose="email_verification")
    resp = {
        "message": "Registration successful. Please verify your email with the 6-digit OTP sent to your inbox.",
        "email": user.email,
        "expires_in_minutes": settings.OTP_EXPIRY_MINUTES,
    }
    if dev_preview:
        resp["dev_otp_preview"] = dev_preview
    return resp


@router.post("/verify-email")
def verify_email(payload: VerifyEmailRequest, request: Request, db: Session = Depends(get_db)):
    enforce_rate_limit(request, scope="verify_otp", limit=12, window_seconds=60, identifier=payload.email)
    email = payload.email.lower().strip()
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found.")
    if user.is_verified:
        return {"message": "Email address is already verified."}

    record = (
        db.query(EmailVerification)
        .filter(
            EmailVerification.user_id == user.id,
            EmailVerification.is_used == False,  # noqa: E712
        )
        .order_by(EmailVerification.id.desc())
        .first()
    )
    if not record:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active verification code found. Please request a new OTP.",
        )

    now = datetime.now(timezone.utc)
    if _as_utc(record.expires_at) < now:
        record.is_used = True
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Verification code has expired. Please request a new OTP.",
        )

    if record.attempts >= settings.OTP_MAX_ATTEMPTS:
        record.is_used = True
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Maximum OTP attempts exceeded. Please request a new verification code.",
        )

    if not verify_sensitive_token(payload.otp_code, record.otp_hash):
        record.attempts += 1
        remaining = max(0, settings.OTP_MAX_ATTEMPTS - record.attempts)
        if remaining == 0:
            record.is_used = True
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid verification code. {remaining} attempt(s) remaining.",
        )

    record.is_used = True
    user.is_verified = True
    db.commit()
    return {"message": "Email verified successfully. You may now sign in."}


@router.post("/resend-otp")
def resend_otp(payload: ResendOtpRequest, request: Request, db: Session = Depends(get_db)):
    enforce_rate_limit(request, scope="resend_otp", limit=5, window_seconds=120, identifier=payload.email)
    email = payload.email.lower().strip()
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found.")
    if user.is_verified:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Account is already verified.")

    latest = (
        db.query(EmailVerification)
        .filter(EmailVerification.user_id == user.id)
        .order_by(EmailVerification.id.desc())
        .first()
    )
    now = datetime.now(timezone.utc)
    if latest and (now - _as_utc(latest.last_sent_at)).total_seconds() < settings.OTP_RESEND_COOLDOWN_SECONDS:
        wait_secs = int(settings.OTP_RESEND_COOLDOWN_SECONDS - (now - _as_utc(latest.last_sent_at)).total_seconds())
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Please wait {max(1, wait_secs)} seconds before requesting another OTP.",
        )

    db.query(EmailVerification).filter(
        EmailVerification.user_id == user.id,
        EmailVerification.is_used == False,  # noqa: E712
    ).update({"is_used": True})

    otp_code = generate_otp_code()
    record = EmailVerification(
        user_id=user.id,
        otp_hash=hash_sensitive_token(otp_code),
        expires_at=now + timedelta(minutes=settings.OTP_EXPIRY_MINUTES),
        attempts=0,
        is_used=False,
        last_sent_at=now,
    )
    db.add(record)
    db.commit()

    dev_preview = send_otp_email(user.email, user.full_name, otp_code, purpose="email_verification")
    resp = {
        "message": "A new verification OTP has been sent to your email address.",
        "expires_in_minutes": settings.OTP_EXPIRY_MINUTES,
    }
    if dev_preview:
        resp["dev_otp_preview"] = dev_preview
    return resp


@router.post("/login", response_model=AuthTokenResponse)
def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    enforce_rate_limit(request, scope="login", limit=12, window_seconds=60, identifier=payload.email)
    email = payload.email.lower().strip()
    user = db.query(User).filter(User.email == email).first()

    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email address or password.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account has been deactivated.",
        )
    if not user.is_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email address is not verified. Please complete OTP verification before signing in.",
        )

    access_token = create_access_token(user.id, user.role.value, user.email)
    refresh_token, refresh_exp = create_refresh_token(user.id)

    db_refresh = RefreshToken(
        user_id=user.id,
        token_hash=hash_sensitive_token(refresh_token),
        expires_at=refresh_exp,
        revoked=False,
    )
    db.add(db_refresh)
    db.commit()

    _set_refresh_cookie(response, request, refresh_token)
    return AuthTokenResponse(
        access_token=access_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=_user_summary(user),
    )


@router.post("/refresh", response_model=AuthTokenResponse)
def refresh_session(
    request: Request,
    response: Response,
    payload: Optional[RefreshTokenRequest] = Body(default=None),
    cc_refresh_token: Optional[str] = Cookie(default=None),
    db: Session = Depends(get_db),
):
    verify_cookie_request_origin(request)
    raw_token = (payload.refresh_token if payload and payload.refresh_token else None) or cc_refresh_token
    if not raw_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token missing.")

    decoded = decode_refresh_token(raw_token)
    if not decoded or not str(decoded.get("sub", "")).isdigit():
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token.")

    token_hash = hash_sensitive_token(raw_token)
    stored = db.query(RefreshToken).filter(RefreshToken.token_hash == token_hash).first()
    now = datetime.now(timezone.utc)
    if not stored or stored.revoked or _as_utc(stored.expires_at) < now:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired or revoked.")

    user = db.query(User).filter(User.id == stored.user_id).first()
    if not user or not user.is_active or not user.is_verified:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User session invalid.")

    # Rotate refresh token
    stored.revoked = True
    new_refresh, new_exp = create_refresh_token(user.id)
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_sensitive_token(new_refresh),
            expires_at=new_exp,
            revoked=False,
        )
    )
    db.commit()

    _set_refresh_cookie(response, request, new_refresh)
    new_access = create_access_token(user.id, user.role.value, user.email)
    return AuthTokenResponse(
        access_token=new_access,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=_user_summary(user),
    )


@router.get("/session", response_model=SessionStatusResponse)
def get_session_status(
    request: Request,
    response: Response,
    cc_refresh_token: Optional[str] = Cookie(default=None),
    db: Session = Depends(get_db),
):
    verify_cookie_request_origin(request)
    if not cc_refresh_token:
        return SessionStatusResponse(authenticated=False)

    decoded = decode_refresh_token(cc_refresh_token)
    if not decoded or not str(decoded.get("sub", "")).isdigit():
        _clear_refresh_cookie(response, request)
        return SessionStatusResponse(authenticated=False)

    token_hash = hash_sensitive_token(cc_refresh_token)
    stored = db.query(RefreshToken).filter(RefreshToken.token_hash == token_hash).first()
    now = datetime.now(timezone.utc)
    if not stored or stored.revoked or _as_utc(stored.expires_at) < now:
        _clear_refresh_cookie(response, request)
        return SessionStatusResponse(authenticated=False)

    user = db.query(User).filter(User.id == stored.user_id).first()
    if not user or not user.is_active or not user.is_verified:
        _clear_refresh_cookie(response, request)
        return SessionStatusResponse(authenticated=False)

    stored.revoked = True
    new_refresh, new_exp = create_refresh_token(user.id)
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_sensitive_token(new_refresh),
            expires_at=new_exp,
            revoked=False,
        )
    )
    db.commit()

    _set_refresh_cookie(response, request, new_refresh)
    new_access = create_access_token(user.id, user.role.value, user.email)
    return SessionStatusResponse(
        authenticated=True,
        access_token=new_access,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=_user_summary(user),
    )



@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    payload: Optional[RefreshTokenRequest] = Body(default=None),
    cc_refresh_token: Optional[str] = Cookie(default=None),
    db: Session = Depends(get_db),
):
    verify_cookie_request_origin(request)
    raw_token = (payload.refresh_token if payload and payload.refresh_token else None) or cc_refresh_token
    if raw_token:
        token_hash = hash_sensitive_token(raw_token)
        stored = db.query(RefreshToken).filter(RefreshToken.token_hash == token_hash).first()
        if stored:
            stored.revoked = True
            db.commit()
    _clear_refresh_cookie(response, request)
    return {"message": "Signed out successfully."}


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, request: Request, db: Session = Depends(get_db)):
    enforce_rate_limit(request, scope="forgot_password", limit=5, window_seconds=120, identifier=payload.email)
    email = payload.email.lower().strip()
    user = db.query(User).filter(User.email == email).first()

    # Always return generic message to avoid user enumeration
    generic_msg = "If an account exists for that email, a 6-digit password reset code has been sent."
    if not user or not user.is_active:
        return {"message": generic_msg}

    now = datetime.now(timezone.utc)
    db.query(PasswordResetToken).filter(
        PasswordResetToken.user_id == user.id,
        PasswordResetToken.is_used == False,  # noqa: E712
    ).update({"is_used": True})

    otp_code = generate_otp_code()
    db.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=hash_sensitive_token(otp_code),
            expires_at=now + timedelta(minutes=settings.OTP_EXPIRY_MINUTES),
            attempts=0,
            is_used=False,
            last_sent_at=now,
        )
    )
    db.commit()

    dev_preview = send_otp_email(user.email, user.full_name, otp_code, purpose="password_reset")
    resp = {"message": generic_msg, "expires_in_minutes": settings.OTP_EXPIRY_MINUTES}
    if dev_preview:
        resp["dev_otp_preview"] = dev_preview
    return resp


@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest, request: Request, db: Session = Depends(get_db)):
    enforce_rate_limit(request, scope="reset_password", limit=8, window_seconds=120, identifier=payload.email)
    email = payload.email.lower().strip()
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid reset request.")

    record = (
        db.query(PasswordResetToken)
        .filter(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.is_used == False,  # noqa: E712
        )
        .order_by(PasswordResetToken.id.desc())
        .first()
    )
    now = datetime.now(timezone.utc)
    if not record or _as_utc(record.expires_at) < now:
        if record:
            record.is_used = True
            db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Reset code has expired or is invalid.")

    if record.attempts >= settings.OTP_MAX_ATTEMPTS:
        record.is_used = True
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many invalid attempts. Please request a new reset code.",
        )

    if not verify_sensitive_token(payload.otp_code, record.token_hash):
        record.attempts += 1
        db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid reset verification code.")

    record.is_used = True
    user.password_hash = hash_password(payload.new_password)
    # Revoke all existing refresh tokens on password reset
    db.query(RefreshToken).filter(RefreshToken.user_id == user.id).update({"revoked": True})
    db.commit()
    return {"message": "Password updated successfully. Please sign in with your new password."}
