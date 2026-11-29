from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.dependencies.auth import get_current_user
from backend.app.models.course import Course, CourseStatus
from backend.app.models.learning import CourseReview, Enrollment
from backend.app.models.user import RefreshToken, User, UserRole
from backend.app.schemas.user import ChangePasswordRequest, UserProfileResponse, UserProfileUpdate
from backend.app.utils.security import hash_password, verify_password

router = APIRouter(prefix="/api/users", tags=["Users & Profiles"])


@router.get("/me", response_model=UserProfileResponse)
def get_my_profile(current_user: User = Depends(get_current_user)):
    return UserProfileResponse(
        id=current_user.id,
        full_name=current_user.full_name,
        email=current_user.email,
        role=current_user.role.value,
        is_verified=current_user.is_verified,
        headline=current_user.headline,
        bio=current_user.bio,
        avatar_url=current_user.avatar_url,
        expertise=current_user.expertise,
        created_at=current_user.created_at,
    )


@router.put("/me", response_model=UserProfileResponse)
def update_my_profile(
    payload: UserProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    current_user.full_name = " ".join(payload.full_name.strip().split())
    current_user.headline = payload.headline.strip() if payload.headline else None
    current_user.bio = payload.bio.strip() if payload.bio else None
    current_user.expertise = payload.expertise.strip() if payload.expertise else None
    current_user.avatar_url = payload.avatar_url.strip() if payload.avatar_url else None
    db.commit()
    db.refresh(current_user)
    return get_my_profile(current_user)


@router.post("/me/change-password")
def change_password(
    payload: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect.",
        )
    current_user.password_hash = hash_password(payload.new_password)
    db.query(RefreshToken).filter(RefreshToken.user_id == current_user.id).update({"revoked": True})
    db.commit()
    return {"message": "Password changed successfully."}


@router.get("/instructors/{instructor_id}")
def get_public_instructor_profile(instructor_id: int, db: Session = Depends(get_db)):
    instructor = (
        db.query(User)
        .filter(User.id == instructor_id, User.role == UserRole.INSTRUCTOR, User.is_verified == True)  # noqa: E712
        .first()
    )
    if not instructor:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Instructor not found.")

    courses = (
        db.query(Course)
        .filter(Course.instructor_id == instructor.id, Course.status == CourseStatus.PUBLISHED)
        .order_by(Course.created_at.desc())
        .all()
    )
    course_ids = [c.id for c in courses]
    total_students = (
        db.query(func.count(Enrollment.id)).filter(Enrollment.course_id.in_(course_ids)).scalar()
        if course_ids
        else 0
    )
    avg_rating = (
        db.query(func.avg(CourseReview.rating)).filter(CourseReview.course_id.in_(course_ids)).scalar()
        if course_ids
        else None
    )

    course_cards = []
    for c in courses:
        c_reviews = db.query(func.avg(CourseReview.rating), func.count(CourseReview.id)).filter(
            CourseReview.course_id == c.id
        ).first()
        c_enrolled = db.query(func.count(Enrollment.id)).filter(Enrollment.course_id == c.id).scalar() or 0
        lesson_count = sum(len(m.lessons) for m in c.modules)
        course_cards.append(
            {
                "id": c.id,
                "title": c.title,
                "slug": c.slug,
                "short_description": c.short_description,
                "category": c.category,
                "difficulty": c.difficulty.value,
                "thumbnail_url": c.thumbnail_url,
                "price": float(c.price),
                "duration_minutes": c.duration_minutes,
                "average_rating": round(float(c_reviews[0]), 2) if c_reviews and c_reviews[0] else 0.0,
                "review_count": int(c_reviews[1]) if c_reviews else 0,
                "enrolled_count": int(c_enrolled),
                "lesson_count": lesson_count,
            }
        )

    return {
        "instructor": {
            "id": instructor.id,
            "full_name": instructor.full_name,
            "headline": instructor.headline,
            "bio": instructor.bio,
            "avatar_url": instructor.avatar_url,
            "expertise": instructor.expertise,
            "created_at": instructor.created_at,
        },
        "stats": {
            "published_courses": len(courses),
            "total_students": int(total_students or 0),
            "average_rating": round(float(avg_rating), 2) if avg_rating else 0.0,
        },
        "courses": course_cards,
    }
