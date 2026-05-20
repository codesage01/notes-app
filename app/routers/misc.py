from fastapi import APIRouter
from app.schemas.schemas import AboutResponse

router = APIRouter(tags=["Info"])


@router.get("/about", response_model=AboutResponse)
def about():
    """Candidate information and feature descriptions."""
    return AboutResponse(
        name="Your Name",
        email="your.email@example.com",
        my_features={
            "Paginated Notes Listing": (
                "GET /notes supports ?page=N&page_size=N query params. "
                "Chosen because large note collections should not be returned in a single "
                "payload — pagination dramatically reduces latency and memory usage."
            ),
            "Full-Text Search": (
                "GET /search?q=keyword searches both title and content of all notes "
                "accessible to the user (owned + shared). Chosen because search is a core "
                "productivity feature of any notes app."
            ),
            "Note Sharing": (
                "POST /notes/{id}/share allows sharing a note with any registered user by "
                "email. Shared users can read but not modify or delete the note, enforcing "
                "the principle of least privilege."
            ),
            "Password Strength Enforcement": (
                "Registration validates minimum 8 chars, at least one uppercase, one "
                "lowercase, and one digit. Chosen to reduce risk of weak credentials "
                "being compromised."
            ),
            "Rate Limiting": (
                "All endpoints are rate-limited per IP using slowapi/Redis-compatible "
                "counters. Mitigates brute-force, scraping, and DDoS risk without "
                "requiring extra infrastructure."
            ),
            "is_shared Flag on Note Response": (
                "NoteResponse includes an is_shared boolean so clients can visually "
                "distinguish notes shared with the user from their own notes — a UX "
                "improvement inspired by Google Drive's 'Shared with me' view."
            ),
        },
    )
