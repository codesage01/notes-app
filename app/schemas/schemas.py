from datetime import datetime
from typing import Optional, List, Dict
from pydantic import BaseModel, EmailStr, field_validator, model_validator
import re


# ── User Schemas ──────────────────────────────────────────────────────────────

class UserRegister(BaseModel):
    email: EmailStr
    password: str

    @field_validator("email")
    @classmethod
    def email_max_length(cls, v: str) -> str:
        if len(v) > 254:
            raise ValueError("Email must not exceed 254 characters")
        return v.lower().strip()

    @field_validator("password")
    @classmethod
    def password_strength(cls, v: str) -> str:
        if len(v) < 8:
            raise ValueError("Password must be at least 8 characters long")
        if len(v) > 128:
            raise ValueError("Password must not exceed 128 characters")
        if not re.search(r"[A-Z]", v):
            raise ValueError("Password must contain at least one uppercase letter")
        if not re.search(r"[a-z]", v):
            raise ValueError("Password must contain at least one lowercase letter")
        if not re.search(r"\d", v):
            raise ValueError("Password must contain at least one digit")
        return v


class UserLogin(BaseModel):
    email: EmailStr
    password: str

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        return v.lower().strip()

    @field_validator("password")
    @classmethod
    def validate_login_password(cls, v: str) -> str:
        if not v or len(v.strip()) == 0:
            raise ValueError("Password cannot be empty or whitespace only")
        # Strip null bytes which crash bcrypt
        cleaned = v.replace("\x00", "")
        if not cleaned:
            raise ValueError("Invalid password")
        return cleaned


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserResponse(BaseModel):
    id: str
    email: str
    created_at: datetime

    model_config = {"from_attributes": True}


# ── Note Schemas ──────────────────────────────────────────────────────────────

class NoteCreate(BaseModel):
    title: str
    content: str

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Title cannot be empty")
        if len(v) > 255:
            raise ValueError("Title must not exceed 255 characters")
        return v

    @field_validator("content")
    @classmethod
    def validate_content(cls, v: str) -> str:
        if len(v) > 100_000:
            raise ValueError("Content must not exceed 100,000 characters")
        return v


class NoteUpdate(BaseModel):
    title: Optional[str] = None
    content: Optional[str] = None

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            v = v.strip()
            if not v:
                raise ValueError("Title cannot be empty")
            if len(v) > 255:
                raise ValueError("Title must not exceed 255 characters")
        return v

    @field_validator("content")
    @classmethod
    def validate_content(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and len(v) > 100_000:
            raise ValueError("Content must not exceed 100,000 characters")
        return v

    @model_validator(mode="after")
    def at_least_one_field(self):
        if self.title is None and self.content is None:
            raise ValueError("At least one of 'title' or 'content' must be provided")
        return self


class NoteResponse(BaseModel):
    id: str
    title: str
    content: str
    created_at: datetime
    updated_at: datetime
    is_shared: bool = False

    model_config = {"from_attributes": True}


class NoteListResponse(BaseModel):
    notes: List[NoteResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class ShareNoteRequest(BaseModel):
    share_with_email: EmailStr

    @field_validator("share_with_email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        return v.lower().strip()


# ── Search Schema ─────────────────────────────────────────────────────────────

class SearchResponse(BaseModel):
    notes: List[NoteResponse]
    total: int
    query: str


# ── About Schema ─────────────────────────────────────────────────────────────

class AboutResponse(BaseModel):
    name: str
    email: str
    my_features: Dict[str, str]

    model_config = {"populate_by_name": True}
