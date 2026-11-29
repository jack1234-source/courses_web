from datetime import datetime
from decimal import Decimal
from typing import List, Optional
from pydantic import BaseModel, Field, field_validator

from backend.app.models.course import CourseStatus, DifficultyLevel
from backend.app.utils.security import is_safe_media_or_link_url


class CourseCreateRequest(BaseModel):
    title: str = Field(..., min_length=4, max_length=200)
    short_description: str = Field(..., min_length=10, max_length=400)
    detailed_description: str = Field(..., min_length=20, max_length=10000)
    category: str = Field(..., min_length=2, max_length=80)
    difficulty: DifficultyLevel = DifficultyLevel.BEGINNER
    thumbnail_url: Optional[str] = Field(None, max_length=512)
    price: Decimal = Field(default=Decimal("0.00"), ge=0, le=999999)
    duration_minutes: int = Field(default=60, ge=0, le=100000)
    learning_objectives: List[str] = Field(default_factory=list)
    prerequisites: List[str] = Field(default_factory=list)
    status: CourseStatus = CourseStatus.DRAFT

    @field_validator("thumbnail_url")
    @classmethod
    def validate_thumbnail(cls, v: Optional[str]) -> Optional[str]:
        if v and not is_safe_media_or_link_url(v):
            raise ValueError("Invalid thumbnail URL scheme.")
        return v


class CourseUpdateRequest(BaseModel):
    title: Optional[str] = Field(None, min_length=4, max_length=200)
    short_description: Optional[str] = Field(None, min_length=10, max_length=400)
    detailed_description: Optional[str] = Field(None, min_length=20, max_length=10000)
    category: Optional[str] = Field(None, min_length=2, max_length=80)
    difficulty: Optional[DifficultyLevel] = None
    thumbnail_url: Optional[str] = Field(None, max_length=512)
    price: Optional[Decimal] = Field(None, ge=0, le=999999)
    duration_minutes: Optional[int] = Field(None, ge=0, le=100000)
    learning_objectives: Optional[List[str]] = None
    prerequisites: Optional[List[str]] = None

    @field_validator("thumbnail_url")
    @classmethod
    def validate_thumbnail(cls, v: Optional[str]) -> Optional[str]:
        if v and not is_safe_media_or_link_url(v):
            raise ValueError("Invalid thumbnail URL scheme.")
        return v


class PublishToggleRequest(BaseModel):
    status: CourseStatus


class ModuleCreateRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    description: Optional[str] = Field(None, max_length=2000)
    display_order: Optional[int] = Field(None, ge=1, le=1000)


class ModuleUpdateRequest(BaseModel):
    title: Optional[str] = Field(None, min_length=2, max_length=200)
    description: Optional[str] = Field(None, max_length=2000)
    display_order: Optional[int] = Field(None, ge=1, le=1000)


class ModuleReorderRequest(BaseModel):
    module_ids: List[int] = Field(..., min_length=1)


class LessonCreateRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    description: Optional[str] = Field(None, max_length=4000)
    notes: Optional[str] = Field(None, max_length=20000)
    video_url: Optional[str] = Field(None, max_length=512)
    resource_url: Optional[str] = Field(None, max_length=512)
    resource_name: Optional[str] = Field(None, max_length=200)
    duration_minutes: int = Field(default=10, ge=1, le=1000)
    display_order: Optional[int] = Field(None, ge=1, le=1000)
    is_free_preview: bool = False

    @field_validator("video_url", "resource_url")
    @classmethod
    def validate_urls(cls, v: Optional[str]) -> Optional[str]:
        if v and not is_safe_media_or_link_url(v):
            raise ValueError("Media/resource URL must use http(s) or a valid local upload path.")
        return v


class LessonUpdateRequest(BaseModel):
    title: Optional[str] = Field(None, min_length=2, max_length=200)
    description: Optional[str] = Field(None, max_length=4000)
    notes: Optional[str] = Field(None, max_length=20000)
    video_url: Optional[str] = Field(None, max_length=512)
    resource_url: Optional[str] = Field(None, max_length=512)
    resource_name: Optional[str] = Field(None, max_length=200)
    duration_minutes: Optional[int] = Field(None, ge=1, le=1000)
    display_order: Optional[int] = Field(None, ge=1, le=1000)
    is_free_preview: Optional[bool] = None

    @field_validator("video_url", "resource_url")
    @classmethod
    def validate_urls(cls, v: Optional[str]) -> Optional[str]:
        if v and not is_safe_media_or_link_url(v):
            raise ValueError("Media/resource URL must use http(s) or a valid local upload path.")
        return v


class LessonPublicSummary(BaseModel):
    id: int
    module_id: int
    title: str
    description: Optional[str] = None
    duration_minutes: int
    display_order: int
    is_free_preview: bool
    has_video: bool
    has_resource: bool
    is_accessible: bool
    is_completed: bool = False
    video_url: Optional[str] = None
    notes: Optional[str] = None
    resource_url: Optional[str] = None
    resource_name: Optional[str] = None


class ModuleOut(BaseModel):
    id: int
    course_id: int
    title: str
    description: Optional[str] = None
    display_order: int
    lessons: List[LessonPublicSummary] = []


class InstructorMini(BaseModel):
    id: int
    full_name: str
    headline: Optional[str] = None
    bio: Optional[str] = None
    avatar_url: Optional[str] = None
    expertise: Optional[str] = None


class CourseCardOut(BaseModel):
    id: int
    title: str
    slug: str
    short_description: str
    category: str
    difficulty: str
    thumbnail_url: Optional[str] = None
    price: float
    duration_minutes: int
    status: str
    instructor: InstructorMini
    average_rating: float
    review_count: int
    enrolled_count: int
    lesson_count: int
    created_at: datetime


class CourseDetailOut(CourseCardOut):
    detailed_description: str
    learning_objectives: List[str]
    prerequisites: List[str]
    modules: List[ModuleOut]
    is_enrolled: bool = False
    is_owner: bool = False
    progress_percent: float = 0.0
    last_accessed_lesson_id: Optional[int] = None
