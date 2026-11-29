from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from backend.app.database import get_db
from backend.app.dependencies.auth import get_optional_user, require_instructor
from backend.app.models.course import Course, CourseModule, Lesson
from backend.app.models.learning import Enrollment, LessonProgress
from backend.app.models.user import User
from backend.app.schemas.course import (
    LessonCreateRequest,
    LessonUpdateRequest,
    ModuleCreateRequest,
    ModuleReorderRequest,
    ModuleUpdateRequest,
)
from backend.app.utils.uploads import save_validated_upload

router = APIRouter(tags=["Modules & Lessons"])


def _recalculate_course_duration(course_id: int, db: Session) -> None:
    total = (
        db.query(func.coalesce(func.sum(Lesson.duration_minutes), 0))
        .join(CourseModule, Lesson.module_id == CourseModule.id)
        .filter(CourseModule.course_id == course_id)
        .scalar()
        or 0
    )
    course = db.query(Course).filter(Course.id == course_id).first()
    if course and int(total) > 0:
        course.duration_minutes = int(total)


@router.post("/api/courses/{course_id}/modules", status_code=status.HTTP_201_CREATED)
def create_module(
    course_id: int,
    payload: ModuleCreateRequest,
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    course = db.query(Course).filter(Course.id == course_id).first()
    if not course:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")
    if course.instructor_id != instructor.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to modify this course.")

    max_order = (
        db.query(func.coalesce(func.max(CourseModule.display_order), 0))
        .filter(CourseModule.course_id == course_id)
        .scalar()
        or 0
    )
    mod = CourseModule(
        course_id=course_id,
        title=payload.title.strip(),
        description=payload.description.strip() if payload.description else None,
        display_order=payload.display_order if payload.display_order is not None else int(max_order) + 1,
    )
    db.add(mod)
    db.commit()
    db.refresh(mod)
    return {
        "id": mod.id,
        "course_id": mod.course_id,
        "title": mod.title,
        "description": mod.description,
        "display_order": mod.display_order,
    }


@router.put("/api/courses/{course_id}/modules/reorder")
def reorder_modules(
    course_id: int,
    payload: ModuleReorderRequest,
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    course = db.query(Course).filter(Course.id == course_id).first()
    if not course:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")
    if course.instructor_id != instructor.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to modify this course.")

    modules = db.query(CourseModule).filter(CourseModule.course_id == course_id).all()
    by_id = {m.id: m for m in modules}
    for idx, mod_id in enumerate(payload.module_ids, start=1):
        if mod_id in by_id:
            by_id[mod_id].display_order = idx
    db.commit()
    return {"message": "Module order updated."}


@router.put("/api/modules/{module_id}")
def update_module(
    module_id: int,
    payload: ModuleUpdateRequest,
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    mod = db.query(CourseModule).options(joinedload(CourseModule.course)).filter(CourseModule.id == module_id).first()
    if not mod:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Module not found.")
    if mod.course.instructor_id != instructor.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to modify this module.")

    if payload.title is not None:
        mod.title = payload.title.strip()
    if payload.description is not None:
        mod.description = payload.description.strip() or None
    if payload.display_order is not None:
        mod.display_order = payload.display_order

    db.commit()
    return {"message": "Module updated successfully."}


@router.delete("/api/modules/{module_id}")
def delete_module(
    module_id: int,
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    mod = db.query(CourseModule).options(joinedload(CourseModule.course)).filter(CourseModule.id == module_id).first()
    if not mod:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Module not found.")
    if mod.course.instructor_id != instructor.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to delete this module.")

    course_id = mod.course_id
    db.delete(mod)
    db.flush()
    _recalculate_course_duration(course_id, db)
    db.commit()
    return {"message": "Module deleted successfully."}


@router.post("/api/modules/{module_id}/lessons", status_code=status.HTTP_201_CREATED)
def create_lesson(
    module_id: int,
    payload: LessonCreateRequest,
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    mod = db.query(CourseModule).options(joinedload(CourseModule.course)).filter(CourseModule.id == module_id).first()
    if not mod:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Module not found.")
    if mod.course.instructor_id != instructor.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to modify this module.")

    max_order = (
        db.query(func.coalesce(func.max(Lesson.display_order), 0))
        .filter(Lesson.module_id == module_id)
        .scalar()
        or 0
    )
    lesson = Lesson(
        module_id=module_id,
        title=payload.title.strip(),
        description=payload.description.strip() if payload.description else None,
        notes=payload.notes.strip() if payload.notes else None,
        video_url=payload.video_url.strip() if payload.video_url else None,
        resource_url=payload.resource_url.strip() if payload.resource_url else None,
        resource_name=payload.resource_name.strip() if payload.resource_name else None,
        duration_minutes=payload.duration_minutes,
        display_order=payload.display_order if payload.display_order is not None else int(max_order) + 1,
        is_free_preview=payload.is_free_preview,
    )
    db.add(lesson)
    db.flush()
    _recalculate_course_duration(mod.course_id, db)
    db.commit()
    db.refresh(lesson)
    return {
        "id": lesson.id,
        "module_id": lesson.module_id,
        "title": lesson.title,
        "display_order": lesson.display_order,
    }


@router.get("/api/lessons/{lesson_id}")
def get_lesson_content(
    lesson_id: int,
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    lesson = (
        db.query(Lesson)
        .options(joinedload(Lesson.module).joinedload(CourseModule.course))
        .filter(Lesson.id == lesson_id)
        .first()
    )
    if not lesson:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lesson not found.")

    course = lesson.module.course
    is_owner = bool(current_user and current_user.id == course.instructor_id)
    enrollment = (
        db.query(Enrollment)
        .filter(Enrollment.user_id == current_user.id, Enrollment.course_id == course.id)
        .first()
        if current_user
        else None
    )
    if not (is_owner or enrollment is not None or lesson.is_free_preview):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Enroll in this course to access this lesson.",
        )

    is_completed = False
    if current_user and enrollment:
        enrollment.last_accessed_lesson_id = lesson.id
        prog = (
            db.query(LessonProgress)
            .filter(LessonProgress.user_id == current_user.id, LessonProgress.lesson_id == lesson.id)
            .first()
        )
        is_completed = bool(prog and prog.is_completed)
        db.commit()

    return {
        "id": lesson.id,
        "module_id": lesson.module_id,
        "course_id": course.id,
        "title": lesson.title,
        "description": lesson.description,
        "notes": lesson.notes,
        "video_url": lesson.video_url,
        "resource_url": lesson.resource_url,
        "resource_name": lesson.resource_name,
        "duration_minutes": lesson.duration_minutes,
        "display_order": lesson.display_order,
        "is_free_preview": lesson.is_free_preview,
        "is_completed": is_completed,
    }


@router.put("/api/lessons/{lesson_id}")
def update_lesson(
    lesson_id: int,
    payload: LessonUpdateRequest,
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    lesson = (
        db.query(Lesson)
        .options(joinedload(Lesson.module).joinedload(CourseModule.course))
        .filter(Lesson.id == lesson_id)
        .first()
    )
    if not lesson:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lesson not found.")
    if lesson.module.course.instructor_id != instructor.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to modify this lesson.")

    if payload.title is not None:
        lesson.title = payload.title.strip()
    if payload.description is not None:
        lesson.description = payload.description.strip() or None
    if payload.notes is not None:
        lesson.notes = payload.notes.strip() or None
    if payload.video_url is not None:
        lesson.video_url = payload.video_url.strip() or None
    if payload.resource_url is not None:
        lesson.resource_url = payload.resource_url.strip() or None
    if payload.resource_name is not None:
        lesson.resource_name = payload.resource_name.strip() or None
    if payload.duration_minutes is not None:
        lesson.duration_minutes = payload.duration_minutes
    if payload.display_order is not None:
        lesson.display_order = payload.display_order
    if payload.is_free_preview is not None:
        lesson.is_free_preview = payload.is_free_preview

    db.flush()
    _recalculate_course_duration(lesson.module.course_id, db)
    db.commit()
    return {"message": "Lesson updated successfully."}


@router.delete("/api/lessons/{lesson_id}")
def delete_lesson(
    lesson_id: int,
    instructor: User = Depends(require_instructor),
    db: Session = Depends(get_db),
):
    lesson = (
        db.query(Lesson)
        .options(joinedload(Lesson.module).joinedload(CourseModule.course))
        .filter(Lesson.id == lesson_id)
        .first()
    )
    if not lesson:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lesson not found.")
    if lesson.module.course.instructor_id != instructor.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to delete this lesson.")

    course_id = lesson.module.course_id
    db.delete(lesson)
    db.flush()
    _recalculate_course_duration(course_id, db)
    db.commit()
    return {"message": "Lesson deleted successfully."}


@router.post("/api/lessons/upload-media")
async def upload_lesson_media(
    media_type: str = Form(..., pattern="^(videos|resources)$"),
    file: UploadFile = File(...),
    _instructor: User = Depends(require_instructor),
):
    url, original_name = await save_validated_upload(file, media_type)
    return {"url": url, "filename": original_name, "media_type": media_type}
