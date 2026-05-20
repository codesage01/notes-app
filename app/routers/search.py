from fastapi import APIRouter, Depends, HTTPException, Query, status, Request
from sqlalchemy.orm import Session
from sqlalchemy import or_
from slowapi import Limiter
from slowapi.util import get_remote_address

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.user import User
from app.models.note import Note, NoteShare
from app.schemas.schemas import SearchResponse, NoteResponse

limiter = Limiter(key_func=get_remote_address)
router = APIRouter(tags=["Search"])


@router.get("/search", status_code=status.HTTP_200_OK, response_model=SearchResponse)
@limiter.limit("30/minute")
def search_notes(
    request: Request,
    q: str = Query(..., min_length=1, max_length=200, description="Search keyword"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Full-text search across note titles and content accessible to the user."""
    q_stripped = q.strip()
    if not q_stripped:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Search query cannot be empty",
        )

    # Get IDs of notes the user can access
    owned_ids = db.query(Note.id).filter(Note.owner_id == current_user.id).subquery()
    shared_ids = db.query(NoteShare.note_id).filter(
        NoteShare.user_id == current_user.id
    ).subquery()

    # Search within accessible notes (case-insensitive LIKE for SQLite/Postgres)
    keyword = f"%{q_stripped}%"
    notes = (
        db.query(Note)
        .filter(
            or_(Note.id.in_(owned_ids), Note.id.in_(shared_ids)),
            or_(
                Note.title.ilike(keyword),
                Note.content.ilike(keyword),
            ),
        )
        .order_by(Note.updated_at.desc())
        .limit(50)
        .all()
    )

    shared_note_ids = {
        s.note_id
        for s in db.query(NoteShare)
        .filter(NoteShare.user_id == current_user.id)
        .all()
    }

    return SearchResponse(
        notes=[
            NoteResponse(
                id=n.id,
                title=n.title,
                content=n.content,
                created_at=n.created_at,
                updated_at=n.updated_at,
                is_shared=n.id in shared_note_ids,
            )
            for n in notes
        ],
        total=len(notes),
        query=q_stripped,
    )
