# Notes App — Backend API

A production-quality multi-user notes service with JWT authentication, note sharing,
full-text search, pagination, and rate limiting. Built with **FastAPI + SQLAlchemy +
SQLite/PostgreSQL**.

---

## Table of Contents

1. [Quick Start](#quick-start)
2. [Project Structure](#project-structure)
3. [API Endpoints](#api-endpoints)
4. [Features](#features)
5. [Running Tests](#running-tests)
6. [Test Coverage Map](#test-coverage-map)
7. [Deployment](#deployment)
8. [Environment Variables](#environment-variables)
9. [Design Decisions](#design-decisions)

---

## Quick Start

### Local (SQLite)

```bash
# 1. Clone and enter the directory
git clone <your-repo-url>
cd notes-app

# 2. Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Copy env file and edit if needed
cp .env.example .env               # edit SECRET_KEY at minimum

# 5. Start the server
uvicorn app.main:app --reload

# 6. Open interactive docs
open http://localhost:8000/docs
```

### Docker (PostgreSQL)

```bash
docker compose up --build
# API available at http://localhost:8000
```

---

## Project Structure

```
notes-app/
├── app/
│   ├── main.py                  # FastAPI app, routers, global error handlers
│   ├── core/
│   │   ├── config.py            # Pydantic settings (env vars)
│   │   ├── database.py          # SQLAlchemy engine + session factory
│   │   └── security.py          # JWT encode/decode, bcrypt hashing, auth dep
│   ├── models/
│   │   ├── user.py              # User ORM model
│   │   └── note.py              # Note + NoteShare ORM models
│   ├── schemas/
│   │   └── schemas.py           # Pydantic request/response schemas
│   ├── routers/
│   │   ├── auth.py              # POST /register, POST /login
│   │   ├── notes.py             # CRUD + share endpoints
│   │   ├── search.py            # GET /search
│   │   └── misc.py              # GET /about
│   └── middleware/
│       └── rate_limit.py        # 429 error handler
├── tests/
│   ├── conftest.py              # Fixtures, DB setup, rate-limit bypass
│   ├── test_register.py         # 30+ tests for POST /register
│   ├── test_login.py            # 30+ tests for POST /login
│   ├── test_get_notes.py        # 40+ tests for GET /notes & GET /notes/{id}
│   ├── test_notes_crud.py       # 50+ tests for POST/PUT/DELETE /notes
│   ├── test_share_search_misc.py# 50+ tests for share, search, about, openapi
│   └── test_security_integration.py # 30+ cross-cutting security + E2E tests
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── pytest.ini
└── .env
```

---

## API Endpoints

### Authentication (no token required)

| Method | Path        | Description                        | Success |
|--------|-------------|------------------------------------|---------|
| POST   | /register   | Register a new user                | 201     |
| POST   | /login      | Authenticate, receive JWT token    | 200     |

#### POST /register
```json
// Request
{ "email": "alice@example.com", "password": "SecurePass1" }

// Response 201
{ "message": "User registered successfully", "email": "alice@example.com" }

// Errors: 409 duplicate email, 422 validation failure
```

**Password rules:** min 8 chars, max 128, at least one uppercase, one lowercase, one digit.

#### POST /login
```json
// Request
{ "email": "alice@example.com", "password": "SecurePass1" }

// Response 200
{ "access_token": "<jwt>", "token_type": "bearer" }

// Error 401
{ "detail": "Invalid email or password" }
```

---

### Notes (JWT required: `Authorization: Bearer <token>`)

| Method | Path                  | Description                         | Success |
|--------|-----------------------|-------------------------------------|---------|
| GET    | /notes                | List all accessible notes (paged)   | 200     |
| GET    | /notes/{id}           | Get a specific note                 | 200     |
| POST   | /notes                | Create a new note                   | 201     |
| PUT    | /notes/{id}           | Update a note (owner only)          | 200     |
| DELETE | /notes/{id}           | Delete a note (owner only)          | 204     |
| POST   | /notes/{id}/share     | Share a note with another user      | 200     |

#### GET /notes — Pagination
```
GET /notes?page=1&page_size=20

Response 200:
{
  "notes": [...],
  "total": 47,
  "page": 1,
  "page_size": 20,
  "total_pages": 3
}
```
- `page`: ≥ 1 (default: 1)
- `page_size`: 1–100 (default: 20)

#### POST /notes
```json
// Request
{ "title": "Meeting Notes", "content": "Discuss roadmap..." }

// Response 201
{
  "id": "uuid",
  "title": "Meeting Notes",
  "content": "Discuss roadmap...",
  "created_at": "2024-01-15T10:30:00Z",
  "updated_at": "2024-01-15T10:30:00Z",
  "is_shared": false
}
```

#### PUT /notes/{id}
At least one of `title` or `content` must be provided.
```json
{ "title": "Updated Title" }              // update title only
{ "content": "Updated content" }          // update content only
{ "title": "New", "content": "New body" } // update both
```

#### POST /notes/{id}/share
```json
// Request
{ "share_with_email": "bob@example.com" }

// Response 200
{ "message": "Note successfully shared with bob@example.com" }
```

---

### Search

| Method | Path    | Description                              | Success |
|--------|---------|------------------------------------------|---------|
| GET    | /search | Full-text search across accessible notes | 200     |

```
GET /search?q=python

Response 200:
{
  "notes": [...],
  "total": 3,
  "query": "python"
}
```
- Searches both `title` and `content`
- Case-insensitive
- Scoped to notes owned by or shared with the authenticated user
- `q` max length: 200 chars

---

### Info (no token required)

| Method | Path         | Description                    |
|--------|--------------|--------------------------------|
| GET    | /about       | Candidate info + feature list  |
| GET    | /openapi.json| OpenAPI 3.0 spec (JSON)        |
| GET    | /health      | Health check                   |
| GET    | /docs        | Swagger UI                     |

---

## Features

### Core (required)
- ✅ User registration with password strength validation
- ✅ JWT authentication (HS256, configurable expiry)
- ✅ Full CRUD for notes
- ✅ Note sharing (shared users can read, not modify/delete)
- ✅ OpenAPI spec at `/openapi.json`

### Stretch goals (all implemented)
- ✅ **Paginated `GET /notes`** — `?page=N&page_size=N`, max 100/page
- ✅ **Full-text search** — `GET /search?q=keyword` across titles and content
- ✅ **Dockerized** — `Dockerfile` + `docker-compose.yml` with PostgreSQL

### Custom features
| Feature | Why |
|---------|-----|
| **`is_shared` flag on NoteResponse** | Client can distinguish owned vs shared notes without extra requests — mirrors Google Drive's "Shared with me" UX |
| **Password strength enforcement at registration** | Reduces weak-credential risk without requiring external auth providers |
| **Per-IP rate limiting** (slowapi) | Mitigates brute-force attacks on `/login` and scraping on note endpoints; no Redis needed in dev |
| **Email normalization** (lowercase + strip) | Prevents duplicate accounts from `User@Example.COM` vs `user@example.com` |
| **bcrypt 72-byte truncation** | Silently avoids a bcrypt footgun where passwords > 72 bytes are silently treated as equal |

---

## Running Tests

```bash
# Install deps (if not already done)
pip install -r requirements.txt

# Run all 249 tests
pytest

# Run with verbose output
pytest -v

# Run a specific file
pytest tests/test_register.py -v

# Run a specific category
pytest -k "Security" -v

# Run with coverage report
pip install pytest-cov
pytest --cov=app --cov-report=html
open htmlcov/index.html
```

---

## Test Coverage Map

249 tests across 6 files, organized by the **Senior QA Engineer framework**:

### test_register.py (30 tests)
Tests `POST /register` across all 6 categories:
| # | Category | Example tests |
|---|----------|---------------|
| 1 | Input Validation | Invalid email formats, SQL injection, emoji in email, type mismatches |
| 2 | Boundary & Limits | Min/max password length (8–128), email max 254 chars |
| 3 | Auth Edge Cases | Duplicate email → 409, password hashed as bcrypt |
| 4 | Error Handling | Wrong HTTP methods (405), malformed JSON (422), 404 on typo URL |
| 5 | Concurrency | Concurrent same-email registration → at most one 201 |
| 6 | Dependency Failures | — |

### test_login.py (35 tests)
Tests `POST /login`:
| # | Category | Example tests |
|---|----------|---------------|
| 1 | Input Validation | Missing fields, wrong types, SQL injection, XSS in password |
| 2 | Boundary & Limits | Very long password (no 500), empty password → 422 |
| 3 | Auth Edge Cases | JWT structure validation, inactive user → 403, tampered token rejected |
| 4 | Error Handling | Wrong methods, malformed JSON, identical error message for unknown email vs wrong password |
| 5 | Concurrency | Multiple concurrent logins all return 200 |
| 6 | Dependency Failures | DB down → 5xx (not hang) |

### test_get_notes.py (40 tests)
Tests `GET /notes` and `GET /notes/{id}`:
| # | Category | Example tests |
|---|----------|---------------|
| 1 | Input Validation | Own vs shared notes, `is_shared` flag, required response fields |
| 2 | Boundary & Limits | Pagination edge cases (page=0, page_size=0, page_size=101, beyond last page) |
| 3 | Auth Edge Cases | No token, expired token, `alg:none` JWT attack, wrong secret |
| 4 | Error Handling | Wrong methods (405), bad query params (422), correct Content-Type |
| 5 | Concurrency | — |
| 6 | Dependency Failures | DB failure → 500 |

### test_notes_crud.py (55 tests)
Tests `POST /notes`, `PUT /notes/{id}`, `DELETE /notes/{id}`:
| # | Category | Example tests |
|---|----------|---------------|
| 1 | Input Validation | Missing fields, XSS stored safely, SQL injection stored safely, null values |
| 2 | Boundary & Limits | Title max 255, content max 100k, empty content allowed |
| 3 | Auth Edge Cases | Only owner can update/delete, shared user cannot modify |
| 4 | Error Handling | Wrong methods (405), malformed JSON (422), double-delete → 404 |
| 5 | Concurrency | Concurrent deletes → all 204/404, no 500 |
| 6 | Dependency Failures | — |

### test_share_search_misc.py (55 tests)
Tests `POST /notes/{id}/share`, `GET /search`, `GET /about`, `GET /openapi.json`:
| # | Category | Example tests |
|---|----------|---------------|
| 1 | Input Validation | Invalid email, share with self → 400, duplicate share idempotent, missing q param |
| 2 | Boundary & Limits | Search query 1–200 chars, case-insensitive matching |
| 3 | Auth Edge Cases | Non-owner cannot share, shared user cannot re-share |
| 4 | Error Handling | Wrong methods, malformed JSON, OpenAPI structure validation |
| 5 | Concurrency | No duplicate NoteShare DB rows on double-share |
| 6 | Dependency Failures | — |

### test_security_integration.py (35 tests)
Cross-cutting security and end-to-end tests:
| Category | Example tests |
|----------|---------------|
| Horizontal Privilege Escalation | User A cannot read/update/delete/share User B's notes |
| IDOR | Sequential ID guessing blocked, valid token + wrong owner → 403 |
| JWT Attacks | `alg:none`, wrong secret, missing `sub`, payload tampering, future-exp wrong sig |
| Password Security | Password not leaked in response, not in JWT, bcrypt hash not in JWT |
| Data Isolation | Search scoped per user, note lists isolated, delete cascades shares |
| End-to-End | Full register→login→create→share→read→update→delete workflow |

---

## Deployment

### Render.com (recommended free tier)

1. Push code to GitHub
2. New Web Service → connect repo
3. **Build Command:** `pip install -r requirements.txt`
4. **Start Command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
5. Add environment variables:
   ```
   DATABASE_URL = postgresql://...   (from Render Postgres)
   SECRET_KEY   = <random 64-char string>
   ```

### Railway.app

```bash
railway init
railway add postgresql
railway up
railway variables set SECRET_KEY="$(openssl rand -hex 32)"
```

### Fly.io

```bash
fly launch
fly postgres create
fly secrets set SECRET_KEY="$(openssl rand -hex 32)"
fly deploy
```

---

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `DATABASE_URL` | `sqlite:///./notes.db` | Database connection string |
| `SECRET_KEY` | *(required in prod)* | JWT signing secret — min 32 chars |
| `ALGORITHM` | `HS256` | JWT algorithm |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `60` | Token lifetime |
| `RATE_LIMIT_PER_MINUTE` | `60` | Global default rate limit |

---

## Design Decisions

### Why FastAPI?
Automatic OpenAPI docs, Pydantic validation, async support, and excellent DX. The
`/openapi.json` endpoint is required by the spec and FastAPI generates it for free.

### Why SQLAlchemy + SQLite/PostgreSQL?
SQLite for zero-config local dev; PostgreSQL for production. The ORM layer means
switching is just a `DATABASE_URL` change.

### Why not store passwords directly?
Passwords are hashed with bcrypt (work factor 12) before storage. Passwords are also
truncated at 72 bytes before hashing to avoid bcrypt's silent truncation behavior where
two different passwords > 72 bytes can hash to the same value.

### Why UUIDs as primary keys?
Prevents IDOR enumeration attacks. Sequential integer IDs let attackers guess
`/notes/1`, `/notes/2`, etc. UUIDs are opaque.

### Note sharing model
A separate `note_shares` join table records which user has access to which note.
This is more flexible than embedding a `shared_with` list in the note row and supports
future features like revocation and audit logging.

### Rate limiting
Per-IP via `slowapi` (a Starlette/FastAPI port of `flask-limiter`). Uses in-memory
storage by default; can be pointed at Redis by changing `storage_uri` in the limiter
config. In tests, each request gets a unique bucket key so limits never fire during the test suite.
