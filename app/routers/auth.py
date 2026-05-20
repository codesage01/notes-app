from fastapi import APIRouter, Depends, HTTPException, status, Request
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from app.core.database import get_db
from app.core.security import hash_password, verify_password, create_access_token
from app.models.user import User
from app.schemas.schemas import UserRegister, UserLogin, TokenResponse
from app.core.config import get_settings
from slowapi import Limiter
from slowapi.util import get_remote_address

settings = get_settings()
limiter = Limiter(key_func=get_remote_address)
router = APIRouter(tags=["Authentication"])

_REGISTER_LIMIT = "10/minute" if not settings.TESTING else "10000/minute"
_LOGIN_LIMIT = "20/minute" if not settings.TESTING else "10000/minute"


@router.post("/register", status_code=status.HTTP_201_CREATED)
@limiter.limit(_REGISTER_LIMIT)
def register(request: Request, payload: UserRegister, db: Session = Depends(get_db)):
    """Register a new user account."""
    existing = db.query(User).filter(User.email == payload.email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )
    safe_password = payload.password[:72]
    user = User(
        email=payload.email,
        hashed_password=hash_password(safe_password),
    )
    try:
        db.add(user)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )
    return {"message": "User registered successfully", "email": user.email}


@router.post("/login", status_code=status.HTTP_200_OK, response_model=TokenResponse)
@limiter.limit(_LOGIN_LIMIT)
def login(request: Request, payload: UserLogin, db: Session = Depends(get_db)):
    """Authenticate and receive a JWT access token."""
    user = db.query(User).filter(User.email == payload.email).first()
    safe_password = payload.password[:72] if payload.password else ""
    if not user or not verify_password(safe_password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is disabled",
        )
    token = create_access_token({"sub": user.id, "email": user.email})
    return TokenResponse(access_token=token)
