from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from backend.app.config import settings
from backend.app.database import Base, SessionLocal, engine
from backend.app.routers import auth, courses, instructor, learner, modules_lessons, payments, reviews, users
from backend.app.services.seed_service import seed_initial_data


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_initial_data(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    description="Programming Course Platform REST API with JWT Auth, Email OTP, Curriculum Management, Progress Tracking, and Razorpay Checkout.",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Requested-With", "X-Razorpay-Signature"],
)

uploads_path = Path(settings.UPLOAD_DIR)
uploads_path.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=str(uploads_path)), name="uploads")

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(courses.router)
app.include_router(modules_lessons.router)
app.include_router(learner.router)
app.include_router(instructor.router)
app.include_router(payments.router)
app.include_router(reviews.router)


@app.get("/api/health", tags=["Health"])
def health_check():
    return {
        "status": "ok",
        "database_dialect": engine.dialect.name,
        "razorpay_mode": "live_or_test_key" if settings.is_razorpay_live_configured else "sandbox_test",
    }
