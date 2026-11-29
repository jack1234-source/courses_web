import json
import secrets
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from backend.app.database import get_db
from backend.app.dependencies.auth import get_optional_user, require_instructor
from backend.app.models.course import Course, CourseModule, CourseStatus, DifficultyLevel
from backend.app.models.learning import CourseReview, Enrollment, LessonProgress
from backend.app.models.user import User
from backend.app.schemas.course import (
    CourseCardOut,
    CourseCreateRequest,
    CourseDetailOut,
    CourseUpdateRequest,
    InstructorMini,
    LessonPublicSummary,
    ModuleOut,
    PublishToggleRequest,
)
from backend.app.utils.security import slugify
from backend.app.utils.uploads import save_validated_upload

router = APIRouter(prefix="/api/courses", tags=["Courses"])


def _parse_json_list(raw: Optional[str]) -> list[str]:
    if not raw:
        return []
    try:
        data = json.loads(raw)
        return [str(item) for item in data] if isinstance(data, list) else []
    except Exception:
        return []


def _build_course_card(course: Course, db: Session) -> CourseCardOut:
    rating_row = (
        db.query(func.avg(CourseReview.rating), func.count(CourseReview.id))
        .filter(CourseReview.course_id == course.id)
        .first()
    )
    enrolled_count = db.query(func.count(Enrollment.id)).filter(Enrollment.course_id == course.id).scalar() or 0
    lesson_count = sum(len(m.lessons) for m in course.modules)
    return CourseCardOut(
        id=course.id,
        title=course.title,
        slug=course.slug,
        short_description=course.short_description,
        category=course.category,
        difficulty=course.difficulty.value,
        thumbnail_url=course.thumbnail_url,
        price=float(course.price),
        duration_minutes=course.duration_minutes,
        status=course.status.value,
        instructor=InstructorMini(
            id=course.instructor.id,
            full_name=course.instructor.full_name,
            headline=course.instructor.headline,
            bio=course.instructor.bio,
            avatar_url=course.instructor.avatar_url,
            expertise=course.instructor.expertise,
        ),
        average_rating=round(float(rating_row[0]), 2) if rating_row and rating_row[0] else 0.0,
        review_count=int(rating_row[1]) if rating_row else 0,
        enrolled_count=int(enrolled_count),
        lesson_count=lesson_count,
        created_at=course.created_at,
    )


@router.get("")
def list_courses(
    search: Optional[str] = Query(default=None, max_length=120),
    category: Optional[str] = Query(default=None, max_length=80),
    instructor: Optional[str] = Query(default=None, max_length=120),
    difficulty: Optional[DifficultyLevel] = Query(default=None),
    price_type: Optional[str] = Query(default=None, pattern="^(free|paid)$"),
    max_price: Optional[float] = Query(default=None, ge=0),
    min_rating: Optional[float] = Query(default=None, ge=0, le=5),
    sort: str = Query(default="newest", pattern="^(newest|price_asc|price_desc|rating|popular)$"),
    db: Session = Depends(get_db),
):
    query = (
        db.query(Course)
        .options(joinedload(Course.instructor), joinedload(Course.modules).joinedload(CourseModule.lessons))
        .filter(Course.status == CourseStatus.PUBLISHED)
    )
    if category:
        query = query.filter(func.lower(Course.category) == category.strip().lower())
    if difficulty:
        query = query.filter(Course.difficulty == difficulty)
    if price_type == "free":
        query = query.filter(Course.price == 0)
    elif price_type == "paid":
        query = query.filter(Course.price > 0)
    if max_price is not None:
        query = query.filter(Course.price <= max_price)

    courses = query.order_by(Course.created_at.desc()).all()

    cards: list[CourseCardOut] = []
    search_q = search.strip().lower() if search else ""
    instr_q = instructor.strip().lower() if instructor else ""

    for c in courses:
        if search_q:
            haystack = " ".join(
                [c.title, c.short_description, c.category, c.difficulty.value, c.instructor.full_name]
            ).lower()
            if search_q not in haystack:
                continue
        if instr_q and instr_q not in c.instructor.full_name.lower():
            continue

        card = _build_course_card(c, db)
        if min_rating is not None and card.average_rating < min_rating:
            continue
        cards.append(card)

    if sort == "price_asc":
        cards.sort(key=lambda x: x.price)
    elif sort == "price_desc":
        cards.sort(key=lambda x: x.price, reverse=True)
    elif sort == "rating":
        cards.sort(key=lambda x: (x.average_rating, x.review_count), reverse=True)
    elif sort == "popular":
        cards.sort(key=lambda x: x.enrolled_count, reverse=True)

    categories = sorted({c.category for c in courses})
    return {
        "courses": [c.model_dump() for c in cards],
        "categories": categories,
        "total": len(cards),
    }


@router.get("/{course_id}", response_model=CourseDetailOut)
def get_course_detail(
    course_id: int,
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    course = (
        db.query(Course)
        .options(joinedload(Course.instructor), joinedload(Course.modules).joinedload(CourseModule.lessons))
        .filter(Course.id == course_id)
        .first()
    )
    if not course:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")

    is_owner = bool(current_user and current_user.id == course.instructor_id)
    if course.status != CourseStatus.PUBLISHED and not is_owner:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")

    enrollment = None
    completed_lesson_ids: set[int] = set()
    if current_user:
        enrollment = (
            db.query(Enrollment)
            .filter(Enrollment.user_id == current_user.id, Enrollment.course_id == course.id)
            .first()
        )
        if enrollment:
            lesson_ids = [l.id for m in course.modules for l in m.lessons]
            if lesson_ids:
                completed_rows = (
                    db.query(LessonProgress.lesson_id)
                    .filter(
                        LessonProgress.user_id == current_user.id,
                        LessonProgress.lesson_id.in_(lesson_ids),
                        LessonProgress.is_completed == True,  # noqa: E712
                    )
                    .all()
                )
                completed_lesson_ids = {r[0] for r in completed_rows}

    is_enrolled = enrollment is not None
    card = _build_course_card(course, db)

    modules_out: list[ModuleOut] = []
    total_lessons = 0
    for m in sorted(course.modules, key=lambda mod: mod.display_order):
        lessons_out: list[LessonPublicSummary] = []
        for l in sorted(m.lessons, key=lambda les: les.display_order):
            total_lessons += 1
            accessible = is_owner or is_enrolled or l.is_free_preview
            lessons_out.append(
                LessonPublicSummary(
                    id=l.id,
                    module_id=l.module_id,
                    title=l.title,
                    description=l.description,
                    duration_minutes=l.duration_minutes,
                    display_order=l.display_order,
                    is_free_preview=l.is_free_preview,
                    has_video=bool(l.video_url),
                    has_resource=bool(l.resource_url),
                    is_accessible=accessible,
                    is_completed=l.id in completed_lesson_ids,
                    video_url=l.video_url if accessible else None,
                    notes=l.notes if accessible else None,
                    resource_url=l.resource_url if accessible else None,
                    resource_name=l.resource_name if accessible else None,
                )
            )
        modules_out.append(
            ModuleOut(
                id=m.id,
                course_id=m.course_id,
                title=m.title,
                description=m.description,
                display_order=m.display_order,
                lessons=lessons_out,
            )
        )

    progress_percent = (
        round((len(completed_lesson_ids) / total_lessons) * 100, 1) if total_lessons > 0 and is_enrolled else 0.0
    )

    return CourseDetailOut(
        **card.model_dump(),
        detailed_description=course.detailed_description,
        learning_objectives=_parse_json_list(course.learning_objectives),
        prerequisites=_parse_json_list(course.prerequisites),
        modules=modules_out,
        is_enrolled=is_enrolled,
        is_owner=is_owner,
        progress_percent=progress_percent,
        last_accessed_lesson_id=enrollment.last_accessed_lesson_id if enrollment else None,
    )


@router.post("/upload-thumbnail")
async def upload_course_thumbnail(
    file: UploadFile = File(...),
    _instructor: User = Depends(require_instructor),
):
    url, original_name = await save_validated_upload(file, "thumbnails")
    return {"url": url, "filename": original_name}


@router.post("", status_code=status.HTTP_201_CREATED)
def create_course(
    payload: CourseCreateRequest,
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    base_slug = slugify(payload.title)
    slug = f"{base_slug}-{secrets.token_hex(3)}"
    course = Course(
        instructor_id=instructor.id,
        title=payload.title.strip(),
        slug=slug,
        short_description=payload.short_description.strip(),
        detailed_description=payload.detailed_description.strip(),
        category=payload.category.strip(),
        difficulty=payload.difficulty,
        thumbnail_url=payload.thumbnail_url.strip() if payload.thumbnail_url else None,
        price=payload.price,
        duration_minutes=payload.duration_minutes,
        learning_objectives=json.dumps([x.strip() for x in payload.learning_objectives if x.strip()]),
        prerequisites=json.dumps([x.strip() for x in payload.prerequisites if x.strip()]),
        status=payload.status,
    )
    db.add(course)
    db.commit()
    db.refresh(course)
    return {"message": "Course created successfully.", "course_id": course.id, "slug": course.slug}


@router.put("/{course_id}")
def update_course(
    course_id: int,
    payload: CourseUpdateRequest,
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    course = db.query(Course).filter(Course.id == course_id).first()
    if not course:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")
    if course.instructor_id != instructor.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You can only edit your own courses.")

    if payload.title is not None:
        course.title = payload.title.strip()
    if payload.short_description is not None:
        course.short_description = payload.short_description.strip()
    if payload.detailed_description is not None:
        course.detailed_description = payload.detailed_description.strip()
    if payload.category is not None:
        course.category = payload.category.strip()
    if payload.difficulty is not None:
        course.difficulty = payload.difficulty
    if payload.thumbnail_url is not None:
        course.thumbnail_url = payload.thumbnail_url.strip() or None
    if payload.price is not None:
        course.price = payload.price
    if payload.duration_minutes is not None:
        course.duration_minutes = payload.duration_minutes
    if payload.learning_objectives is not None:
        course.learning_objectives = json.dumps([x.strip() for x in payload.learning_objectives if x.strip()])
    if payload.prerequisites is not None:
        course.prerequisites = json.dumps([x.strip() for x in payload.prerequisites if x.strip()])

    db.commit()
    return {"message": "Course updated successfully.", "course_id": course.id}


@router.patch("/{course_id}/publish")
def toggle_course_publish(
    course_id: int,
    payload: PublishToggleRequest,
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    course = db.query(Course).options(joinedload(Course.modules).joinedload(CourseModule.lessons)).filter(Course.id == course_id).first()
    if not course:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")
    if course.instructor_id != instructor.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You can only publish your own courses.")

    if payload.status == CourseStatus.PUBLISHED:
        lesson_count = sum(len(m.lessons) for m in course.modules)
        if lesson_count == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Add at least one module and lesson before publishing this course.",
            )

    course.status = payload.status
    db.commit()
    return {"message": f"Course status updated to {course.status.value}.", "status": course.status.value}


@router.delete("/{course_id}")
def delete_course(
    course_id: int,
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    course = db.query(Course).filter(Course.id == course_id).first()
    if not course:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")
    if course.instructor_id != instructor.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You can only delete your own courses.")

    db.delete(course)
    db.commit()
    return {"message": "Course deleted successfully."}
