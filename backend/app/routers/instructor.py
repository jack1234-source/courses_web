from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from backend.app.database import get_db
from backend.app.dependencies.auth import require_instructor
from backend.app.models.course import Course, CourseModule, CourseStatus
from backend.app.models.learning import CourseReview, Enrollment, LessonProgress, Payment, PaymentStatus
from backend.app.models.user import User

router = APIRouter(prefix="/api/instructors", tags=["Instructor Dashboard & Analytics"])


@router.get("/courses")
def get_instructor_courses(instructor: User = Depends(require_instructor), db: Session = Depends(get_db)):
    courses = (
        db.query(Course)
        .options(joinedload(Course.modules).joinedload(CourseModule.lessons))
        .filter(Course.instructor_id == instructor.id)
        .order_by(Course.created_at.desc())
        .all()
    )
    result = []
    for c in courses:
        enrolled_count = db.query(func.count(Enrollment.id)).filter(Enrollment.course_id == c.id).scalar() or 0
        sales_row = (
            db.query(func.count(Payment.id), func.coalesce(func.sum(Payment.amount), 0))
            .filter(Payment.course_id == c.id, Payment.status == PaymentStatus.SUCCESS)
            .first()
        )
        rating_row = (
            db.query(func.avg(CourseReview.rating), func.count(CourseReview.id))
            .filter(CourseReview.course_id == c.id)
            .first()
        )
        result.append(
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
                "status": c.status.value,
                "module_count": len(c.modules),
                "lesson_count": sum(len(m.lessons) for m in c.modules),
                "enrolled_count": int(enrolled_count),
                "sales_count": int(sales_row[0]) if sales_row else 0,
                "revenue": float(sales_row[1]) if sales_row else 0.0,
                "average_rating": round(float(rating_row[0]), 2) if rating_row and rating_row[0] else 0.0,
                "review_count": int(rating_row[1]) if rating_row else 0,
                "created_at": c.created_at,
                "updated_at": c.updated_at,
            }
        )
    return {"courses": result}


@router.get("/dashboard")
def get_instructor_dashboard(instructor: User = Depends(require_instructor), db: Session = Depends(get_db)):
    courses = get_instructor_courses(instructor=instructor, db=db)["courses"]
    total_courses = len(courses)
    published_courses = sum(1 for c in courses if c["status"] == CourseStatus.PUBLISHED.value)
    draft_courses = total_courses - published_courses
    total_students = sum(c["enrolled_count"] for c in courses)
    total_sales = sum(c["sales_count"] for c in courses)
    total_revenue = round(sum(c["revenue"] for c in courses), 2)

    return {
        "instructor": {
            "id": instructor.id,
            "full_name": instructor.full_name,
            "email": instructor.email,
        },
        "stats": {
            "total_courses": total_courses,
            "published_courses": published_courses,
            "draft_courses": draft_courses,
            "total_students": total_students,
            "total_sales": total_sales,
            "total_revenue": total_revenue,
        },
        "recent_courses": courses[:6],
        "courses": courses,
    }


@router.get("/courses/{course_id}/students")
def get_course_students(
    course_id: int,
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    course = (
        db.query(Course)
        .options(joinedload(Course.modules).joinedload(CourseModule.lessons))
        .filter(Course.id == course_id)
        .first()
    )
    if not course:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")
    if course.instructor_id != instructor.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to view students for this course.")

    lesson_ids = [l.id for m in course.modules for l in m.lessons]
    total_lessons = len(lesson_ids)

    enrollments = (
        db.query(Enrollment)
        .options(joinedload(Enrollment.learner), joinedload(Enrollment.payment))
        .filter(Enrollment.course_id == course_id)
        .order_by(Enrollment.enrolled_at.desc())
        .all()
    )

    students = []
    for enr in enrollments:
        completed = (
            db.query(LessonProgress)
            .filter(
                LessonProgress.user_id == enr.user_id,
                LessonProgress.lesson_id.in_(lesson_ids),
                LessonProgress.is_completed == True,  # noqa: E712
            )
            .count()
            if lesson_ids
            else 0
        )
        pct = round((completed / total_lessons) * 100, 1) if total_lessons > 0 else 0.0
        students.append(
            {
                "learner_id": enr.learner.id,
                "full_name": enr.learner.full_name,
                "email": enr.learner.email,
                "enrolled_at": enr.enrolled_at,
                "completed_lessons": completed,
                "total_lessons": total_lessons,
                "progress_percent": pct,
                "amount_paid": float(enr.payment.amount) if enr.payment else 0.0,
            }
        )

    return {
        "course": {"id": course.id, "title": course.title, "total_lessons": total_lessons},
        "students": students,
    }


@router.get("/revenue")
def get_instructor_revenue(instructor: User = Depends(require_instructor), db: Session = Depends(get_db)):
    course_ids = [c.id for c in db.query(Course.id).filter(Course.instructor_id == instructor.id).all()]
    if not course_ids:
        return {
            "summary": {"total_revenue": 0.0, "total_sales": 0, "currency": "INR"},
            "course_breakdown": [],
            "transactions": [],
        }

    payments = (
        db.query(Payment)
        .options(joinedload(Payment.course), joinedload(Payment.learner))
        .filter(Payment.course_id.in_(course_ids))
        .order_by(Payment.created_at.desc())
        .all()
    )
    successful = [p for p in payments if p.status == PaymentStatus.SUCCESS]
    total_revenue = round(sum(float(p.amount) for p in successful), 2)

    courses_data = get_instructor_courses(instructor=instructor, db=db)["courses"]
    breakdown = [
        {
            "course_id": c["id"],
            "title": c["title"],
            "price": c["price"],
            "sales_count": c["sales_count"],
            "revenue": c["revenue"],
            "status": c["status"],
        }
        for c in courses_data
    ]

    transactions = [
        {
            "id": p.id,
            "course_id": p.course_id,
            "course_title": p.course.title if p.course else "Course",
            "learner_name": p.learner.full_name if p.learner else "Learner",
            "learner_email": p.learner.email if p.learner else "",
            "razorpay_order_id": p.razorpay_order_id,
            "razorpay_payment_id": p.razorpay_payment_id,
            "amount": float(p.amount),
            "currency": p.currency,
            "status": p.status.value,
            "created_at": p.created_at,
        }
        for p in payments
    ]

    return {
        "summary": {
            "total_revenue": total_revenue,
            "total_sales": len(successful),
            "currency": "INR",
        },
        "course_breakdown": breakdown,
        "transactions": transactions,
    }
