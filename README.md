# CodeCraft Academy — Programming Course Learning Platform

A full-stack programming course platform built with **HTML5, CSS3, and Vanilla JavaScript (ES Modules)** on the frontend and **Python FastAPI + SQLAlchemy** on the backend. The frontend is served as static files; no React, Vite, or frontend build step is required.

## Architecture Overview

- **Frontend (`frontend/`)**: Pure HTML5, CSS3, and modular vanilla JavaScript (`api.js`, `auth.js`, `courses.js`, `learner.js`, `instructor.js`, `payments.js`, `ui.js`) communicating with the backend via the Fetch API.
- **Backend (`backend/app/`)**: FastAPI application with modular routers, Pydantic v2 validation, SQLAlchemy ORM (11 relational tables), Argon2id password hashing, JWT access + rotating refresh tokens, 6-digit SMTP email OTP verification, rate limiting (Redis-optional with in-memory fallback), secure file uploads, and Razorpay payment + webhook HMAC verification.
- **Migrations (`migrations/`)**: Alembic migration scripts targeting MariaDB/MySQL (with zero-config SQLite fallback for local preview when `DATABASE_URL` is unset).

## Prerequisites

- Python 3.11+
- Node.js 20+ (used by the port 3000 gateway server `server.ts` during preview)
- MariaDB 10.6+ or MySQL 8.0+ (optional for local preview; required for production)
- Optional: Redis 7+ for distributed rate limiting
- Optional: SMTP server credentials & Razorpay Test Mode keys (`rzp_test_...`)

## Setup & Installation

### 1. Configure Environment Variables

Copy `.env.example` to `.env`:

```bash
cp .env.example .env
```

Configure the following variables in `.env`:
- `DATABASE_URL`: e.g. `mysql+pymysql://codecraft_user:your_password@127.0.0.1:3306/codecraft_lms` (if omitted or left with placeholder, the backend uses local SQLite `backend/dev_platform.db`).
- `JWT_SECRET_KEY` & `JWT_REFRESH_SECRET_KEY`: strong random strings for signing tokens.
- `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`: SMTP credentials for OTP verification and password resets. Port `465` uses implicit TLS; port `587` uses STARTTLS. For Gmail, use `smtp.gmail.com`, port `465`, your Gmail address, and a Google App Password (not your account password); set `SMTP_FROM` to that authorized address. Without SMTP settings, development shows an OTP preview, while production requires SMTP to be configured.
- `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET`: Razorpay Test Mode keys (when unset, the built-in Razorpay Test Checkout simulator executes real backend order creation and HMAC-SHA256 verification).
- `REDIS_URL`: optional Redis connection URI.

### 2. Install Python Dependencies

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
```

### 3. Install Node.js Dependencies

```bash
npm install
```

### 4. Initialize MariaDB / MySQL Database & Run Migrations

Create the database in MariaDB/MySQL:

```sql
CREATE DATABASE codecraft_lms CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'codecraft_user'@'localhost' IDENTIFIED BY 'your_password';
GRANT ALL PRIVILEGES ON codecraft_lms.* TO 'codecraft_user'@'localhost';
FLUSH PRIVILEGES;
```

Run Alembic migrations:

```bash
alembic upgrade head
```

### 5. Run the Application

Option A — Unified Gateway on port `3000` (starts FastAPI on `:8088`, configurable via `FASTAPI_PORT`, and serves `frontend/`):

```bash
npm run dev
```

Option B — Run FastAPI backend standalone on `:8088`:

```bash
uvicorn backend.app.main:app --reload --port 8088
```

Interactive Swagger API documentation is available at `/docs` (`http://localhost:3000/docs` or `http://localhost:8088/docs`).

## Sample Seeded Accounts

On initial startup against an empty database, sample courses and test accounts are automatically seeded:
- **Learner**: `alex.rivera@codecraft.academy` / `Learner123!`
- **Instructor**: `elena.vance@codecraft.academy` / `Instructor123!`
- **Instructor**: `marcus.chen@codecraft.academy` / `Instructor123!`

## Running Tests

Run the backend pytest suite:

```bash
.venv/bin/pytest backend/tests/test_api.py -v
```
