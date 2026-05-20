from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query, Request
from sqlalchemy.orm import Session
from sqlalchemy import or_, and_
from slowapi import Limiter
from slowapi.util import get_remote_address

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.user import User
from app.models.note import Note, NoteShare
from app.schemas.schemas import (
    NoteCreate, NoteUpdate, NoteResponse,
    NoteListResponse, ShareNoteRequest, SearchResponse,
)

limiter = Limiter(key_func=get_remote_address)
router = APIRouter(prefix="/notes", tags=["Notes"])

MAX_PAGE_SIZE = 100
DEFAULT_PAGE_SIZE = 20


def _note_to_response(note: Note, is_shared: bool = False) -> NoteResponse:
    return NoteResponse(
        id=note.id,
        title=note.title,
        content=note.content,
        created_at=note.created_at,
        updated_at=note.updated_at,
        is_shared=is_shared,
    )


def _can_access_note(note: Note, user: User, db: Session) -> bool:
    """Returns True if user owns or has been shared the note."""
    if note.owner_id == user.id:
        return True
    share = db.query(NoteShare).filter(
        NoteShare.note_id == note.id,
        NoteShare.user_id == user.id,
    ).first()
    return share is not None


# ── GET /notes ─────────────────────────────────────────────────────────────

@router.get("", status_code=status.HTTP_200_OK, response_model=NoteListResponse)
@limiter.limit("60/minute")
def get_all_notes(
    request: Request,
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE, description="Items per page"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get all notes owned by or shared with the authenticated user (paginated)."""
    # Notes the user owns
    owned_ids = db.query(Note.id).filter(Note.owner_id == current_user.id).subquery()
    # Notes shared with the user
    shared_ids = db.query(NoteShare.note_id).filter(NoteShare.user_id == current_user.id).subquery()

    total_query = db.query(Note).filter(
        or_(Note.id.in_(owned_ids), Note.id.in_(shared_ids))
    )
    total = total_query.count()

    notes = (
        total_query
        .order_by(Note.updated_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    shared_note_ids = {s.note_id for s in db.query(NoteShare).filter(
        NoteShare.user_id == current_user.id
    ).all()}

    total_pages = max(1, (total + page_size - 1) // page_size)

    return NoteListResponse(
        notes=[_note_to_response(n, is_shared=n.id in shared_note_ids) for n in notes],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


# ── GET /notes/{id} ───────────────────────────────────────────────────────

@router.get("/{note_id}", status_code=status.HTTP_200_OK, response_model=NoteResponse)
@limiter.limit("120/minute")
def get_note(
    request: Request,
    note_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get a specific note by ID. User must own or have share access."""
    note = db.query(Note).filter(Note.id == note_id).first()
    if note is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Note not found")
    if not _can_access_note(note, current_user, db):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    is_shared = note.owner_id != current_user.id
    return _note_to_response(note, is_shared=is_shared)


# ── POST /notes ───────────────────────────────────────────────────────────

@router.post("", status_code=status.HTTP_201_CREATED, response_model=NoteResponse)
@limiter.limit("30/minute")
def create_note(
    request: Request,
    payload: NoteCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Create a new note for the authenticated user."""
    note = Note(
        title=payload.title,
        content=payload.content,
        owner_id=current_user.id,
    )
    db.add(note)
    db.commit()
    db.refresh(note)
    return _note_to_response(note)


# ── PUT /notes/{id} ───────────────────────────────────────────────────────

@router.put("/{note_id}", status_code=status.HTTP_200_OK, response_model=NoteResponse)
@limiter.limit("60/minute")
def update_note(
    request: Request,
    note_id: str,
    payload: NoteUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Update an existing note. Only the owner can update."""
    note = db.query(Note).filter(Note.id == note_id).first()
    if note is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Note not found")
    if note.owner_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the note owner can update it",
        )
    if payload.title is not None:
        note.title = payload.title
    if payload.content is not None:
        note.content = payload.content
    note.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(note)
    return _note_to_response(note)


# ── DELETE /notes/{id} ────────────────────────────────────────────────────

@router.delete("/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
@limiter.limit("30/minute")
def delete_note(
    request: Request,
    note_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete a note. Only the owner can delete."""
    note = db.query(Note).filter(Note.id == note_id).first()
    if note is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Note not found")
    if note.owner_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the note owner can delete it",
        )
    db.delete(note)
    db.commit()


# ── POST /notes/{id}/share ────────────────────────────────────────────────

@router.post("/{note_id}/share", status_code=status.HTTP_200_OK)
@limiter.limit("20/minute")
def share_note(
    request: Request,
    note_id: str,
    payload: ShareNoteRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Share a note with another registered user."""
    note = db.query(Note).filter(Note.id == note_id).first()
    if note is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Note not found")
    if note.owner_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the note owner can share it",
        )
    if payload.share_with_email == current_user.email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot share a note with yourself",
        )

    target_user = db.query(User).filter(User.email == payload.share_with_email).first()
    if target_user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No user found with that email address",
        )

    existing_share = db.query(NoteShare).filter(
        NoteShare.note_id == note_id,
        NoteShare.user_id == target_user.id,
    ).first()
    if existing_share:
        return {"message": f"Note is already shared with {payload.share_with_email}"}

    share = NoteShare(note_id=note_id, user_id=target_user.id)
    db.add(share)
    db.commit()
    return {"message": f"Note successfully shared with {payload.share_with_email}"}
