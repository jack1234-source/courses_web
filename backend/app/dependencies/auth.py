from typing import Optional

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.models.user import User, UserRole
from backend.app.utils.security import decode_access_token

bearer_scheme = HTTPBearer(auto_error=False)


def _extract_user_from_token(token: Optional[str], db: Session) -> Optional[User]:
    if not token:
        return None
    payload = decode_access_token(token)
    if not payload:
        return None
    sub = payload.get("sub")
    if not sub or not str(sub).isdigit():
        return None
    user = db.query(User).filter(User.id == int(sub)).first()
    if not user or not user.is_active or not user.is_verified:
        return None
    return user


def get_optional_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> Optional[User]:
    token = credentials.credentials if credentials else None
    return _extract_user_from_token(token, db)


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials required.",
        )
    user = _extract_user_from_token(credentials.credentials, db)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
        )
    return user


def require_learner(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != UserRole.LEARNER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Learner account required for this action.",
        )
    return current_user


def require_instructor(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != UserRole.INSTRUCTOR:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Instructor account required for this action.",
        )
    return current_user


def verify_cookie_request_origin(request: Request) -> None:
    """Protect cookie-backed refresh/logout endpoints against cross-site request forgery."""
    origin = request.headers.get("origin")
    requested_with = request.headers.get("x-requested-with")
    host = request.headers.get("x-forwarded-host") or request.headers.get("host") or ""
    if origin:
        if host and host not in origin and "localhost:3000" not in origin and "127.0.0.1:3000" not in origin:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-origin request rejected.")
    elif requested_with != "XMLHttpRequest" and request.headers.get("content-type", "").startswith("application/json") is False:
        # Allow explicit JSON API calls (e.g. Swagger / curl with body) while blocking plain form CSRF
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Missing security header.")
