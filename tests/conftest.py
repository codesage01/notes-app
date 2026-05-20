"""
Pytest configuration and shared fixtures for the Notes API test suite.
Uses in-file SQLite and disables rate limiting for clean, isolated tests.
"""
import os
import pytest
from unittest.mock import patch
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# ── Patch rate limiter BEFORE importing app ───────────────────────────────────
# slowapi checks limits per request; we replace the key func with one that
# returns a unique key per request so limits are never shared across tests.
import uuid as _uuid
_counter = [0]
def _unique_key(request):
    _counter[0] += 1
    return f"test-{_counter[0]}"

import slowapi.util as _su
_su.get_remote_address = _unique_key  # every request gets a fresh bucket

# Now import app — routers already imported get_remote_address at module level,
# so we also monkey-patch the limiters on the routers after import.
from app.main import app
from app.core.database import Base, get_db
from app.core.security import hash_password, create_access_token
from app.models.user import User
from app.models.note import Note, NoteShare

# Patch each router's limiter key func
import app.routers.auth as _auth_router
import app.routers.notes as _notes_router
import app.routers.search as _search_router
for _mod in (_auth_router, _notes_router, _search_router):
    if hasattr(_mod, 'limiter'):
        _mod.limiter._key_func = _unique_key

# ── In-memory SQLite ──────────────────────────────────────────────────────────
TEST_DATABASE_URL = "sqlite:///./test_notes.db"

engine = create_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db


@pytest.fixture(scope="session", autouse=True)
def create_test_schema():
    """Create tables once per session."""
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)
    try:
        os.remove("test_notes.db")
    except FileNotFoundError:
        pass


@pytest.fixture(autouse=True)
def clean_db():
    """Wipe all rows before each test for full isolation."""
    yield
    db = TestingSessionLocal()
    try:
        db.query(NoteShare).delete()
        db.query(Note).delete()
        db.query(User).delete()
        db.commit()
    finally:
        db.close()


@pytest.fixture
def client():
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


@pytest.fixture
def db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


# ── Helper factories ──────────────────────────────────────────────────────────

def make_user(db, email="test@example.com", password="Password1"):
    user = User(email=email, hashed_password=hash_password(password))
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def make_token(user: User) -> str:
    return create_access_token({"sub": user.id, "email": user.email})


def auth_headers(user: User) -> dict:
    return {"Authorization": f"Bearer {make_token(user)}"}


def make_note(db, owner: User, title="Test Note", content="Some content"):
    note = Note(title=title, content=content, owner_id=owner.id)
    db.add(note)
    db.commit()
    db.refresh(note)
    return note


# ── Common fixtures ───────────────────────────────────────────────────────────

@pytest.fixture
def user(db):
    return make_user(db)


@pytest.fixture
def user2(db):
    return make_user(db, email="user2@example.com")


@pytest.fixture
def user_headers(user):
    return auth_headers(user)


@pytest.fixture
def user2_headers(user2):
    return auth_headers(user2)


@pytest.fixture
def note(db, user):
    return make_note(db, user)
