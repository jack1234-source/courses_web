import json
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy.orm import Session

from backend.app.models.course import Course, CourseModule, CourseStatus, DifficultyLevel, Lesson
from backend.app.models.learning import CourseReview, Enrollment, LessonProgress, Payment, PaymentStatus
from backend.app.models.user import User, UserRole
from backend.app.utils.security import hash_password


def seed_initial_data(db: Session) -> None:
    """Populate realistic sample instructors, learner, courses, modules, lessons, and reviews on empty DB."""
    if db.query(User).count() > 0:
        return

    elena = User(
        full_name="Dr. Elena Vance",
        email="elena.vance@codecraft.academy",
        password_hash=hash_password("Instructor123!"),
        role=UserRole.INSTRUCTOR,
        is_verified=True,
        is_active=True,
        headline="Principal Systems Architect & Python Educator",
        bio="12+ years building high-throughput APIs and distributed services in Python and SQL. Former staff engineer mentoring backend teams.",
        expertise="Python, FastAPI, Distributed Systems, SQL",
    )
    marcus = User(
        full_name="Marcus Chen",
        email="marcus.chen@codecraft.academy",
        password_hash=hash_password("Instructor123!"),
        role=UserRole.INSTRUCTOR,
        is_verified=True,
        is_active=True,
        headline="Frontend Architecture & Algorithms Lead",
        bio="Specializes in zero-framework browser engineering, DOM performance, and algorithmic problem solving for production web apps.",
        expertise="JavaScript, Web Standards, Algorithms, Systems",
    )
    alex = User(
        full_name="Alex Rivera",
        email="alex.rivera@codecraft.academy",
        password_hash=hash_password("Learner123!"),
        role=UserRole.LEARNER,
        is_verified=True,
        is_active=True,
        headline="Backend Developer in Training",
        bio="Building full-stack APIs and leveling up in SQL internals and Python concurrency.",
    )
    db.add_all([elena, marcus, alex])
    db.flush()

    courses_spec = [
        {
            "instructor": elena,
            "title": "FastAPI & Production Python Architecture",
            "slug": "fastapi-production-python-architecture",
            "short_description": "Design modular REST APIs, Pydantic v2 validation pipelines, JWT auth, and transactional database layers.",
            "detailed_description": "Build production-grade Python web services from scratch using FastAPI, SQLAlchemy 2.0, and MariaDB/MySQL. You will structure clean router boundaries, implement Argon2 password security, enforce role-based access control, and verify payment webhooks.",
            "category": "Python",
            "difficulty": DifficultyLevel.INTERMEDIATE,
            "thumbnail_url": "/src/assets/images/course_python_backend_1795934559633.jpg",
            "price": Decimal("1499.00"),
            "status": CourseStatus.PUBLISHED,
            "objectives": [
                "Structure layered FastAPI applications with clean dependencies and Pydantic schemas",
                "Implement Argon2 password hashing, rotating JWT refresh tokens, and OTP workflows",
                "Design transactional SQLAlchemy models with MariaDB/MySQL indexing",
                "Verify third-party payment webhooks with constant-time HMAC signatures",
            ],
            "prerequisites": [
                "Comfort writing Python functions, classes, and virtual environments",
                "Basic familiarity with HTTP methods and JSON payloads",
            ],
            "modules": [
                {
                    "title": "Foundations & Application Layout",
                    "description": "Project layout, Pydantic settings, and dependency injection.",
                    "lessons": [
                        {
                            "title": "Designing Clean FastAPI Boundaries",
                            "description": "Separating routers, schemas, services, and ORM models for long-term maintainability.",
                            "duration": 14,
                            "preview": True,
                            "notes": "## Clean FastAPI Architecture\n\nKeep HTTP routing thin and move domain invariants into dedicated service functions.\n\n```python\nfrom fastapi import APIRouter, Depends\nfrom sqlalchemy.orm import Session\n\n@router.get('/courses/{course_id}')\ndef read_course(course_id: int, db: Session = Depends(get_db)):\n    return course_service.get_published_or_owned(db, course_id)\n```",
                        },
                        {
                            "title": "Strict Input Validation with Pydantic v2",
                            "description": "Field constraints, custom validators, and safe URL sanitization.",
                            "duration": 18,
                            "preview": False,
                            "notes": "## Validating Untrusted Input\n\nReject unexpected types and dangerous URL schemes before data ever reaches the ORM layer.\n\n```python\nfrom pydantic import BaseModel, Field, field_validator\n\nclass CourseCreate(BaseModel):\n    title: str = Field(..., min_length=4, max_length=200)\n    price: float = Field(ge=0)\n```",
                        },
                    ],
                },
                {
                    "title": "Authentication & Transactional Persistence",
                    "description": "JWT rotation, Argon2id hashing, and atomic payment confirmation.",
                    "lessons": [
                        {
                            "title": "Argon2 Hashing & Rotating Refresh Tokens",
                            "description": "Preventing token replay with hashed refresh token storage and revocation.",
                            "duration": 22,
                            "preview": False,
                            "notes": "## Refresh Token Rotation\n\nStore only HMAC-SHA256 digests of refresh tokens in `refresh_tokens`, never raw tokens. Rotate and revoke on every refresh call.",
                        },
                        {
                            "title": "Atomic Order Verification & Enrollment",
                            "description": "Ensuring duplicate payments never create duplicate enrollments.",
                            "duration": 20,
                            "preview": False,
                            "notes": "## Payment Transactions\n\nAlways calculate order amounts from database prices and confirm enrollments inside an atomic transaction.",
                        },
                    ],
                },
            ],
        },
        {
            "instructor": marcus,
            "title": "Data Structures & Algorithms in Python",
            "slug": "data-structures-algorithms-python",
            "short_description": "Master trees, graphs, dynamic programming, and complexity analysis with visual trace walkthroughs.",
            "detailed_description": "Build algorithmic intuition for technical interviews and high-performance engineering. Every module breaks down recurrence relations, invariant proofs, and clean Python implementations.",
            "category": "Algorithms",
            "difficulty": DifficultyLevel.INTERMEDIATE,
            "thumbnail_url": "/src/assets/images/course_algorithms_ds_1795934557522.jpg",
            "price": Decimal("1299.00"),
            "status": CourseStatus.PUBLISHED,
            "objectives": [
                "Analyze Big-O time and space bounds accurately",
                "Implement BFS, DFS, Dijkstra, and topological sorting on weighted graphs",
                "Solve dynamic programming problems via memoization and tabulation",
            ],
            "prerequisites": [
                "Basic Python loops, recursion, lists, and dictionaries",
            ],
            "modules": [
                {
                    "title": "Trees & Balanced Search Structures",
                    "description": "Binary search trees, traversals, and heap priority queues.",
                    "lessons": [
                        {
                            "title": "Iterative vs Recursive Tree Traversals",
                            "description": "In-order, pre-order, and level-order BFS patterns.",
                            "duration": 16,
                            "preview": True,
                            "notes": "## Tree Traversal Patterns\n\n```python\nfrom collections import deque\n\ndef level_order(root):\n    if not root:\n        return []\n    q, out = deque([root]), []\n    while q:\n        node = q.popleft()\n        out.append(node.val)\n        if node.left: q.append(node.left)\n        if node.right: q.append(node.right)\n    return out\n```",
                        },
                        {
                            "title": "Binary Heaps & Top-K Streaming",
                            "description": "Using heapq for O(N log K) streaming problems.",
                            "duration": 19,
                            "preview": False,
                            "notes": "## Priority Queues\n\nMaintain a min-heap of size K to track the top K elements in linearithmic time.",
                        },
                    ],
                },
                {
                    "title": "Graph Shortest Paths",
                    "description": "Adjacency lists, cycle detection, and Dijkstra's algorithm.",
                    "lessons": [
                        {
                            "title": "Dijkstra's Algorithm Step by Step",
                            "description": "Relaxing edges with a min-heap for non-negative weighted graphs.",
                            "duration": 24,
                            "preview": False,
                            "notes": "## Shortest Path Relaxation\n\nKeep a `dist` dictionary initialized to infinity and pop the minimum tentative node from the heap.",
                        },
                    ],
                },
            ],
        },
        {
            "instructor": marcus,
            "title": "Modern Vanilla JavaScript & DOM Architecture",
            "slug": "modern-vanilla-js-dom-architecture",
            "short_description": "Build modular, framework-free web applications with ES modules, Fetch API, and clean state management.",
            "detailed_description": "Discover how modern browsers handle ES modules, event delegation, AbortController fetch lifecycles, and accessible custom dialogs without heavy framework overhead.",
            "category": "JavaScript",
            "difficulty": DifficultyLevel.BEGINNER,
            "thumbnail_url": "/src/assets/images/course_web_vanilla_1795934558985.jpg",
            "price": Decimal("899.00"),
            "status": CourseStatus.PUBLISHED,
            "objectives": [
                "Organize vanilla JavaScript projects into clean ES modules",
                "Build XSS-safe DOM rendering helpers without unsafe innerHTML injection",
                "Coordinate async Fetch API requests, retries, and optimistic UI updates",
            ],
            "prerequisites": [
                "Foundational HTML & CSS familiarity",
            ],
            "modules": [
                {
                    "title": "ES Modules & Safe DOM Rendering",
                    "description": "Modular architecture and safe template composition.",
                    "lessons": [
                        {
                            "title": "Zero-Framework State & Event Delegation",
                            "description": "Scaling interactive lists with single root event listeners.",
                            "duration": 15,
                            "preview": True,
                            "notes": "## Event Delegation\n\nAttach a single click listener to a parent container and match `event.target.closest('[data-action]')` for constant memory usage.",
                        },
                        {
                            "title": "Designing a Reusable Fetch API Client",
                            "description": "Handling bearer headers, token refresh queues, and structured errors.",
                            "duration": 20,
                            "preview": False,
                            "notes": "## Fetch Wrapper Pattern\n\nCentralize response parsing, error normalization, and 401 refresh retries in `api.js`.",
                        },
                    ],
                }
            ],
        },
        {
            "instructor": elena,
            "title": "Relational Databases & SQL Mastery",
            "slug": "relational-databases-sql-mastery",
            "short_description": "Master normalization, composite indexes, EXPLAIN plans, and MariaDB/MySQL transactions.",
            "detailed_description": "Go beyond basic SELECT queries. Learn B-Tree index mechanics, covering indexes, foreign key cascades, deadlock avoidance, and SQLAlchemy query tuning.",
            "category": "Databases",
            "difficulty": DifficultyLevel.INTERMEDIATE,
            "thumbnail_url": "/src/assets/images/course_sql_databases_1795934558824.jpg",
            "price": Decimal("1199.00"),
            "status": CourseStatus.PUBLISHED,
            "objectives": [
                "Normalize schemas cleanly to 3NF with meaningful unique constraints",
                "Diagnose slow queries using EXPLAIN and composite indexes",
                "Handle ACID transactions and row-level locking safely",
            ],
            "prerequisites": [
                "Basic familiarity with tables and primary keys",
            ],
            "modules": [
                {
                    "title": "Schema Modeling & B-Tree Indexing",
                    "description": "Designing relational tables that stay fast at scale.",
                    "lessons": [
                        {
                            "title": "Composite Indexes & Leftmost Prefix Rule",
                            "description": "Ordering index columns to accelerate filter + sort queries.",
                            "duration": 18,
                            "preview": True,
                            "notes": "## Index Column Ordering\n\nPlace equality predicates first and range predicates last in composite B-Tree indexes:\n\n```sql\nCREATE INDEX ix_courses_status_category_diff\nON courses (status, category, difficulty);\n```",
                        },
                        {
                            "title": "ACID Transactions & Unique Constraints",
                            "description": "Preventing race conditions in enrollment and billing ledgers.",
                            "duration": 21,
                            "preview": False,
                            "notes": "## Database-Level Invariants\n\nCombine `UniqueConstraint('user_id', 'course_id')` with transactional commits so concurrent requests never double-enroll.",
                        },
                    ],
                }
            ],
        },
        {
            "instructor": elena,
            "title": "Systems Programming & Concurrency",
            "slug": "systems-programming-concurrency",
            "short_description": "Understand async event loops, worker pools, rate limiters, and memory-safe synchronization.",
            "detailed_description": "Learn how concurrent servers stay responsive under load. Build sliding-window rate limiters, bounded worker queues, and non-blocking I/O pipelines.",
            "category": "Systems",
            "difficulty": DifficultyLevel.ADVANCED,
            "thumbnail_url": "/src/assets/images/course_systems_concurrency_1795934559482.jpg",
            "price": Decimal("1799.00"),
            "status": CourseStatus.PUBLISHED,
            "objectives": [
                "Distinguish CPU-bound vs I/O-bound concurrency models",
                "Implement Redis-backed and in-memory sliding-window rate limiters",
                "Prevent race conditions and deadlocks in multi-worker backends",
            ],
            "prerequisites": [
                "Strong Python or systems language background",
            ],
            "modules": [
                {
                    "title": "Concurrency Primitives & Rate Limiting",
                    "description": "Thread safety, locks, and sliding-window traffic shaping.",
                    "lessons": [
                        {
                            "title": "Building a Sliding-Window Rate Limiter",
                            "description": "Using sorted sets in Redis and deques in memory to protect auth endpoints.",
                            "duration": 25,
                            "preview": True,
                            "notes": "## Sliding Window Rate Limiting\n\nEvict timestamps older than `now - window` and compare remaining cardinality against the request threshold.",
                        },
                    ],
                }
            ],
        },
        {
            "instructor": marcus,
            "title": "Python Foundations & CLI Tooling",
            "slug": "python-foundations-cli-tooling",
            "short_description": "Free introductory track covering Python 3.11 syntax, virtual environments, typing, and CLI scripts.",
            "detailed_description": "Start your programming journey with clean Python practices from day one. Enroll for free, write type-checked functions, and build practical command-line utilities.",
            "category": "Python",
            "difficulty": DifficultyLevel.BEGINNER,
            "thumbnail_url": "/src/assets/images/hero_coding_workspace_1795934557438.jpg",
            "price": Decimal("0.00"),
            "status": CourseStatus.PUBLISHED,
            "objectives": [
                "Set up isolated Python virtual environments cleanly",
                "Write readable functions with type hints and dataclasses",
                "Package and test command-line scripts with pytest",
            ],
            "prerequisites": [
                "No prior programming experience required",
            ],
            "modules": [
                {
                    "title": "Getting Started with Python 3.11",
                    "description": "Environment setup, variables, control flow, and functions.",
                    "lessons": [
                        {
                            "title": "Virtual Environments & Project Structure",
                            "description": "Why dependency isolation prevents version conflicts.",
                            "duration": 12,
                            "preview": True,
                            "notes": "## Isolated Environments\n\nCreate a dedicated `.venv` per project and pin dependencies in `requirements.txt`.",
                        },
                        {
                            "title": "Clean Functions & Type Annotations",
                            "description": "Writing self-documenting Python code with `typing`.",
                            "duration": 15,
                            "preview": True,
                            "notes": "## Type Annotations\n\n```python\ndef format_duration(minutes: int) -> str:\n    hours, mins = divmod(minutes, 60)\n    return f'{hours}h {mins}m' if hours else f'{mins}m'\n```",
                        },
                    ],
                }
            ],
        },
        {
            "instructor": elena,
            "title": "Distributed Caching & Redis Patterns (Draft)",
            "slug": "distributed-caching-redis-patterns-draft",
            "short_description": "Cache invalidation, pub/sub fanout, and distributed locks for high-scale APIs.",
            "detailed_description": "Upcoming instructor draft course covering production Redis patterns, eviction policies, and stampede prevention.",
            "category": "Systems",
            "difficulty": DifficultyLevel.ADVANCED,
            "thumbnail_url": "/src/assets/images/course_systems_concurrency_1795934559482.jpg",
            "price": Decimal("1599.00"),
            "status": CourseStatus.DRAFT,
            "objectives": [
                "Prevent cache stampedes with single-flight locking",
                "Design TTL + event-driven invalidation strategies",
            ],
            "prerequisites": ["Experience with REST APIs and SQL"],
            "modules": [
                {
                    "title": "Cache Topologies",
                    "description": "Write-through vs look-aside caching.",
                    "lessons": [
                        {
                            "title": "Look-Aside Caching & Stampede Control",
                            "description": "Protecting backend databases during cold cache bursts.",
                            "duration": 18,
                            "preview": False,
                            "notes": "Draft lesson notes.",
                        }
                    ],
                }
            ],
        },
    ]

    created_courses = []
    for spec in courses_spec:
        total_duration = sum(l["duration"] for m in spec["modules"] for l in m["lessons"])
        course = Course(
            instructor_id=spec["instructor"].id,
            title=spec["title"],
            slug=spec["slug"],
            short_description=spec["short_description"],
            detailed_description=spec["detailed_description"],
            category=spec["category"],
            difficulty=spec["difficulty"],
            thumbnail_url=spec["thumbnail_url"],
            price=spec["price"],
            duration_minutes=total_duration,
            learning_objectives=json.dumps(spec["objectives"]),
            prerequisites=json.dumps(spec["prerequisites"]),
            status=spec["status"],
        )
        db.add(course)
        db.flush()

        for m_idx, mod_spec in enumerate(spec["modules"], start=1):
            mod = CourseModule(
                course_id=course.id,
                title=mod_spec["title"],
                description=mod_spec["description"],
                display_order=m_idx,
            )
            db.add(mod)
            db.flush()
            for l_idx, les_spec in enumerate(mod_spec["lessons"], start=1):
                lesson = Lesson(
                    module_id=mod.id,
                    title=les_spec["title"],
                    description=les_spec["description"],
                    notes=les_spec["notes"],
                    duration_minutes=les_spec["duration"],
                    display_order=l_idx,
                    is_free_preview=les_spec["preview"],
                )
                db.add(lesson)
        created_courses.append(course)

    db.flush()

    # Seed one verified paid enrollment + partial progress + reviews for Alex Rivera
    fastapi_course = created_courses[0]
    first_lesson = fastapi_course.modules[0].lessons[0]
    second_lesson = fastapi_course.modules[0].lessons[1]

    seed_payment = Payment(
        user_id=alex.id,
        course_id=fastapi_course.id,
        razorpay_order_id="order_seed_fastapi_001",
        razorpay_payment_id="pay_seed_fastapi_001",
        razorpay_signature="seed_verified_signature",
        amount=fastapi_course.price,
        currency="INR",
        status=PaymentStatus.SUCCESS,
    )
    db.add(seed_payment)
    db.flush()

    seed_enrollment = Enrollment(
        user_id=alex.id,
        course_id=fastapi_course.id,
        payment_id=seed_payment.id,
        last_accessed_lesson_id=second_lesson.id,
    )
    db.add(seed_enrollment)
    db.add(
        LessonProgress(
            user_id=alex.id,
            lesson_id=first_lesson.id,
            is_completed=True,
            completed_at=datetime.now(timezone.utc),
        )
    )
    db.add(
        CourseReview(
            user_id=alex.id,
            course_id=fastapi_course.id,
            rating=5,
            comment="Exceptionally clear breakdown of FastAPI layering, Argon2 auth, and transactional payments.",
        )
    )

    db.commit()
