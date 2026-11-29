from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, joinedload

from backend.app.database import get_db
from backend.app.dependencies.auth import require_learner
from backend.app.models.course import Course, CourseModule, CourseStatus, Lesson
from backend.app.models.learning import Enrollment, LessonProgress, Payment
from backend.app.models.user import User
from backend.app.schemas.learning import LessonCompleteRequest

router = APIRouter(tags=["Learner Dashboard & Progress"])


def _compute_course_progress(user_id: int, course: Course, db: Session) -> tuple[int, int, float]:
    lesson_ids = [l.id for m in course.modules for l in m.lessons]
    total = len(lesson_ids)
    if total == 0:
        return 0, 0, 0.0
    completed = (
        db.query(LessonProgress)
        .filter(
            LessonProgress.user_id == user_id,
            LessonProgress.lesson_id.in_(lesson_ids),
            LessonProgress.is_completed == True,  # noqa: E712
        )
        .count()
    )
    percent = round((completed / total) * 100, 1)
    return completed, total, percent


def _first_lesson_id(course: Course) -> int | None:
    for m in sorted(course.modules, key=lambda x: x.display_order):
        lessons = sorted(m.lessons, key=lambda y: y.display_order)
        if lessons:
            return lessons[0].id
    return None


@router.post("/api/courses/{course_id}/enroll-free", status_code=status.HTTP_201_CREATED)
def enroll_in_free_course(
    course_id: int,
    learner: User = Depends(require_learner),
    db: Session = Depends(get_db),
):
    course = (
        db.query(Course)
        .options(joinedload(Course.modules).joinedload(CourseModule.lessons))
        .filter(Course.id == course_id, Course.status == CourseStatus.PUBLISHED)
        .first()
    )
    if not course:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")
    if float(course.price) > 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This is a paid course. Complete checkout to enroll.",
        )

    existing = (
        db.query(Enrollment)
        .filter(Enrollment.user_id == learner.id, Enrollment.course_id == course.id)
        .first()
    )
    if existing:
        return {"message": "Already enrolled in this course.", "enrollment_id": existing.id}

    enrollment = Enrollment(
        user_id=learner.id,
        course_id=course.id,
        last_accessed_lesson_id=_first_lesson_id(course),
    )
    db.add(enrollment)
    db.commit()
    db.refresh(enrollment)
    return {"message": "Enrolled successfully.", "enrollment_id": enrollment.id}


@router.get("/api/learners/my-courses")
def get_my_courses(learner: User = Depends(require_learner), db: Session = Depends(get_db)):
    enrollments = (
        db.query(Enrollment)
        .options(
            joinedload(Enrollment.course).joinedload(Course.instructor),
            joinedload(Enrollment.course).joinedload(Course.modules).joinedload(CourseModule.lessons),
        )
        .filter(Enrollment.user_id == learner.id)
        .order_by(Enrollment.updated_at.desc())
        .all()
    )

    items = []
    for enr in enrollments:
        course = enr.course
        completed_count, total_count, pct = _compute_course_progress(learner.id, course, db)
        resume_lesson_id = enr.last_accessed_lesson_id or _first_lesson_id(course)
        items.append(
            {
                "enrollment_id": enr.id,
                "course_id": course.id,
                "title": course.title,
                "category": course.category,
                "difficulty": course.difficulty.value,
                "thumbnail_url": course.thumbnail_url,
                "instructor_name": course.instructor.full_name,
                "duration_minutes": course.duration_minutes,
                "completed_lessons": completed_count,
                "total_lessons": total_count,
                "progress_percent": pct,
                "is_completed": pct >= 100.0 and total_count > 0,
                "last_accessed_lesson_id": resume_lesson_id,
                "enrolled_at": enr.enrolled_at,
                "completed_at": enr.completed_at,
            }
        )
    return {"courses": items}


@router.get("/api/learners/payments")
def get_learner_payments(learner: User = Depends(require_learner), db: Session = Depends(get_db)):
    payments = (
        db.query(Payment)
        .options(joinedload(Payment.course))
        .filter(Payment.user_id == learner.id)
        .order_by(Payment.created_at.desc())
        .all()
    )
    return {
        "payments": [
            {
                "id": p.id,
                "course_id": p.course_id,
                "course_title": p.course.title if p.course else "Course",
                "razorpay_order_id": p.razorpay_order_id,
                "razorpay_payment_id": p.razorpay_payment_id,
                "amount": float(p.amount),
                "currency": p.currency,
                "status": p.status.value,
                "failure_reason": p.failure_reason,
                "created_at": p.created_at,
            }
            for p in payments
        ]
    }


@router.get("/api/learners/dashboard")
def get_learner_dashboard(learner: User = Depends(require_learner), db: Session = Depends(get_db)):
    my_courses = get_my_courses(learner=learner, db=db)["courses"]
    total_enrolled = len(my_courses)
    completed_courses = sum(1 for c in my_courses if c["is_completed"])
    in_progress_courses = sum(1 for c in my_courses if not c["is_completed"])
    avg_progress = (
        round(sum(c["progress_percent"] for c in my_courses) / total_enrolled, 1)
        if total_enrolled > 0
        else 0.0
    )

    recent_progress = (
        db.query(LessonProgress)
        .options(joinedload(LessonProgress.lesson).joinedload(Lesson.module).joinedload(CourseModule.course))
        .filter(LessonProgress.user_id == learner.id, LessonProgress.is_completed == True)  # noqa: E712
        .order_by(LessonProgress.updated_at.desc())
        .limit(5)
        .all()
    )
    recent_activity = [
        {
            "lesson_id": lp.lesson_id,
            "lesson_title": lp.lesson.title,
            "course_id": lp.lesson.module.course_id,
            "course_title": lp.lesson.module.course.title,
            "completed_at": lp.completed_at,
        }
        for lp in recent_progress
        if lp.lesson and lp.lesson.module and lp.lesson.module.course
    ]

    recent_payments = get_learner_payments(learner=learner, db=db)["payments"][:5]

    continue_learning = None
    in_progress = [c for c in my_courses if not c["is_completed"]]
    if in_progress:
        continue_learning = in_progress[0]
    elif my_courses:
        continue_learning = my_courses[0]

    return {
        "user": {
            "id": learner.id,
            "full_name": learner.full_name,
            "email": learner.email,
        },
        "stats": {
            "total_enrolled": total_enrolled,
            "in_progress": in_progress_courses,
            "completed": completed_courses,
            "average_progress": avg_progress,
        },
        "continue_learning": continue_learning,
        "courses": my_courses,
        "recent_activity": recent_activity,
        "recent_payments": recent_payments,
    }


@router.post("/api/lessons/{lesson_id}/access")
def record_lesson_access(
    lesson_id: int,
    learner: User = Depends(require_learner),
    db: Session = Depends(get_db),
):
    lesson = (
        db.query(Lesson)
        .options(joinedload(Lesson.module))
        .filter(Lesson.id == lesson_id)
        .first()
    )
    if not lesson:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lesson not found.")

    enrollment = (
        db.query(Enrollment)
        .filter(Enrollment.user_id == learner.id, Enrollment.course_id == lesson.module.course_id)
        .first()
    )
    if not enrollment:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not enrolled in this course.")

    enrollment.last_accessed_lesson_id = lesson.id
    db.commit()
    return {"message": "Last accessed lesson updated.", "lesson_id": lesson.id}


@router.post("/api/lessons/{lesson_id}/complete")
def toggle_lesson_completion(
    lesson_id: int,
    payload: LessonCompleteRequest,
    learner: User = Depends(require_learner),
    db: Session = Depends(get_db),
):
    lesson = (
        db.query(Lesson)
        .options(joinedload(Lesson.module).joinedload(CourseModule.course).joinedload(Course.modules).joinedload(CourseModule.lessons))
        .filter(Lesson.id == lesson_id)
        .first()
    )
    if not lesson:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lesson not found.")

    course = lesson.module.course
    enrollment = (
        db.query(Enrollment)
        .filter(Enrollment.user_id == learner.id, Enrollment.course_id == course.id)
        .first()
    )
    if not enrollment:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You must be enrolled in this course to track lesson completion.",
        )

    now = datetime.now(timezone.utc)
    progress = (
        db.query(LessonProgress)
        .filter(LessonProgress.user_id == learner.id, LessonProgress.lesson_id == lesson.id)
        .first()
    )
    if progress:
        progress.is_completed = payload.completed
        progress.completed_at = now if payload.completed else None
    else:
        progress = LessonProgress(
            user_id=learner.id,
            lesson_id=lesson.id,
            is_completed=payload.completed,
            completed_at=now if payload.completed else None,
        )
        db.add(progress)

    enrollment.last_accessed_lesson_id = lesson.id
    db.flush()

    completed_count, total_count, pct = _compute_course_progress(learner.id, course, db)
    enrollment.completed_at = now if (total_count > 0 and completed_count == total_count) else None
    db.commit()

    return {
        "lesson_id": lesson.id,
        "is_completed": payload.completed,
        "completed_lessons": completed_count,
        "total_lessons": total_count,
        "progress_percent": pct,
        "course_completed": enrollment.completed_at is not None,
    }


@router.get("/api/courses/{course_id}/progress")
def get_course_progress(
    course_id: int,
    learner: User = Depends(require_learner),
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

    enrollment = (
        db.query(Enrollment)
        .filter(Enrollment.user_id == learner.id, Enrollment.course_id == course_id)
        .first()
    )
    if not enrollment:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not enrolled in this course.")

    completed_count, total_count, pct = _compute_course_progress(learner.id, course, db)
    lesson_ids = [l.id for m in course.modules for l in m.lessons]
    completed_ids = [
        r[0]
        for r in db.query(LessonProgress.lesson_id)
        .filter(
            LessonProgress.user_id == learner.id,
            LessonProgress.lesson_id.in_(lesson_ids) if lesson_ids else False,
            LessonProgress.is_completed == True,  # noqa: E712
        )
        .all()
    ]
    return {
        "course_id": course_id,
        "completed_lessons": completed_count,
        "total_lessons": total_count,
        "progress_percent": pct,
        "completed_lesson_ids": completed_ids,
        "last_accessed_lesson_id": enrollment.last_accessed_lesson_id,
        "completed_at": enrollment.completed_at,
    }
