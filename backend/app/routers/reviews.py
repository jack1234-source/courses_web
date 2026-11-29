from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from backend.app.database import get_db
from backend.app.dependencies.auth import require_learner
from backend.app.models.course import Course, CourseStatus
from backend.app.models.learning import CourseReview, Enrollment
from backend.app.models.user import User
from backend.app.schemas.learning import ReviewCreateRequest

router = APIRouter(tags=["Course Reviews"])


@router.get("/api/courses/{course_id}/reviews")
def list_course_reviews(course_id: int, db: Session = Depends(get_db)):
    course = db.query(Course).filter(Course.id == course_id, Course.status == CourseStatus.PUBLISHED).first()
    if not course:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")

    reviews = (
        db.query(CourseReview)
        .options(joinedload(CourseReview.learner))
        .filter(CourseReview.course_id == course_id)
        .order_by(CourseReview.created_at.desc())
        .all()
    )
    avg = db.query(func.avg(CourseReview.rating)).filter(CourseReview.course_id == course_id).scalar()
    return {
        "average_rating": round(float(avg), 2) if avg else 0.0,
        "total_reviews": len(reviews),
        "reviews": [
            {
                "id": r.id,
                "user_id": r.user_id,
                "learner_name": r.learner.full_name,
                "rating": r.rating,
                "comment": r.comment,
                "created_at": r.created_at,
            }
            for r in reviews
        ],
    }


@router.post("/api/courses/{course_id}/reviews", status_code=status.HTTP_201_CREATED)
def submit_course_review(
    course_id: int,
    payload: ReviewCreateRequest,
    learner: User = Depends(require_learner),
    db: Session = Depends(get_db),
):
    course = db.query(Course).filter(Course.id == course_id, Course.status == CourseStatus.PUBLISHED).first()
    if not course:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")

    enrolled = (
        db.query(Enrollment)
        .filter(Enrollment.user_id == learner.id, Enrollment.course_id == course_id)
        .first()
    )
    if not enrolled:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only enrolled learners can submit a review for this course.",
        )

    existing = (
        db.query(CourseReview)
        .filter(CourseReview.user_id == learner.id, CourseReview.course_id == course_id)
        .first()
    )
    if existing:
        existing.rating = payload.rating
        existing.comment = payload.comment.strip()
        db.commit()
        return {"message": "Your review has been updated.", "review_id": existing.id}

    review = CourseReview(
        user_id=learner.id,
        course_id=course_id,
        rating=payload.rating,
        comment=payload.comment.strip(),
    )
    db.add(review)
    db.commit()
    db.refresh(review)
    return {"message": "Review submitted successfully.", "review_id": review.id}
