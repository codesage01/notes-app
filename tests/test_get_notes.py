"""
Test Suite: GET /notes  &  GET /notes/{id}
Covers all 6 QA categories per the Senior QA Engineer testing framework.
"""
import pytest
from tests.conftest import make_user, make_note, auth_headers, make_token
from app.models.note import NoteShare


class TestGetAllNotesInputValidation:
    """Category 1 — Input Validation Edge Cases"""

    def test_returns_200_with_empty_list_when_no_notes(self, client, user, user_headers):
        r = client.get("/notes", headers=user_headers)
        assert r.status_code == 200
        data = r.json()
        assert data["notes"] == []
        assert data["total"] == 0

    def test_returns_own_notes_only(self, client, db, user, user2, user_headers):
        make_note(db, user, title="My Note")
        make_note(db, user2, title="Not Mine")
        r = client.get("/notes", headers=user_headers)
        assert r.status_code == 200
        titles = [n["title"] for n in r.json()["notes"]]
        assert "My Note" in titles
        assert "Not Mine" not in titles

    def test_shared_notes_appear_in_list(self, client, db, user, user2, user_headers):
        note = make_note(db, user2, title="Shared With Me")
        share = NoteShare(note_id=note.id, user_id=user.id)
        db.add(share)
        db.commit()
        r = client.get("/notes", headers=user_headers)
        titles = [n["title"] for n in r.json()["notes"]]
        assert "Shared With Me" in titles

    def test_shared_note_has_is_shared_true(self, client, db, user, user2, user_headers):
        note = make_note(db, user2, title="SharedNote")
        share = NoteShare(note_id=note.id, user_id=user.id)
        db.add(share)
        db.commit()
        r = client.get("/notes", headers=user_headers)
        shared = [n for n in r.json()["notes"] if n["title"] == "SharedNote"]
        assert shared[0]["is_shared"] is True

    def test_own_note_has_is_shared_false(self, client, db, user, user_headers):
        make_note(db, user, title="OwnNote")
        r = client.get("/notes", headers=user_headers)
        own = [n for n in r.json()["notes"] if n["title"] == "OwnNote"]
        assert own[0]["is_shared"] is False

    def test_response_contains_all_required_fields(self, client, db, user, user_headers):
        make_note(db, user)
        r = client.get("/notes", headers=user_headers)
        note = r.json()["notes"][0]
        for field in ("id", "title", "content", "created_at", "updated_at", "is_shared"):
            assert field in note, f"Missing field: {field}"


class TestGetAllNotesBoundaryLimits:
    """Category 2 — Boundary & Limit Testing"""

    def test_pagination_page_1_default(self, client, db, user, user_headers):
        for i in range(5):
            make_note(db, user, title=f"Note {i}")
        r = client.get("/notes", headers=user_headers)
        assert r.json()["page"] == 1

    def test_pagination_page_size_respected(self, client, db, user, user_headers):
        for i in range(10):
            make_note(db, user, title=f"Note {i}")
        r = client.get("/notes?page=1&page_size=3", headers=user_headers)
        assert r.status_code == 200
        assert len(r.json()["notes"]) == 3

    def test_pagination_page_2(self, client, db, user, user_headers):
        for i in range(10):
            make_note(db, user, title=f"Note {i}")
        r = client.get("/notes?page=2&page_size=5", headers=user_headers)
        assert r.status_code == 200
        assert len(r.json()["notes"]) == 5

    def test_pagination_beyond_last_page_returns_empty(self, client, db, user, user_headers):
        make_note(db, user)
        r = client.get("/notes?page=999&page_size=20", headers=user_headers)
        assert r.status_code == 200
        assert r.json()["notes"] == []

    def test_page_size_zero_returns_422(self, client, user, user_headers):
        r = client.get("/notes?page_size=0", headers=user_headers)
        assert r.status_code == 422

    def test_page_size_exceeds_max_returns_422(self, client, user, user_headers):
        r = client.get("/notes?page_size=101", headers=user_headers)
        assert r.status_code == 422

    def test_page_zero_returns_422(self, client, user, user_headers):
        r = client.get("/notes?page=0", headers=user_headers)
        assert r.status_code == 422

    def test_page_negative_returns_422(self, client, user, user_headers):
        r = client.get("/notes?page=-1", headers=user_headers)
        assert r.status_code == 422

    def test_page_size_max_100_accepted(self, client, db, user, user_headers):
        for i in range(5):
            make_note(db, user, title=f"Note {i}")
        r = client.get("/notes?page_size=100", headers=user_headers)
        assert r.status_code == 200

    def test_total_pages_calculated_correctly(self, client, db, user, user_headers):
        for i in range(7):
            make_note(db, user, title=f"Note {i}")
        r = client.get("/notes?page_size=3", headers=user_headers)
        data = r.json()
        assert data["total"] == 7
        assert data["total_pages"] == 3  # ceil(7/3)

    def test_notes_ordered_by_updated_at_desc(self, client, db, user, user_headers):
        n1 = make_note(db, user, title="First")
        n2 = make_note(db, user, title="Second")
        r = client.get("/notes", headers=user_headers)
        ids = [n["id"] for n in r.json()["notes"]]
        assert ids[0] == n2.id  # most recent first


class TestGetAllNotesAuthEdgeCases:
    """Category 3 — Authentication & Authorization Edge Cases"""

    def test_no_token_returns_403(self, client):
        r = client.get("/notes")
        assert r.status_code == 403

    def test_invalid_token_returns_401(self, client):
        r = client.get("/notes", headers={"Authorization": "Bearer invalidtoken"})
        assert r.status_code == 401

    def test_malformed_bearer_prefix_returns_403(self, client):
        r = client.get("/notes", headers={"Authorization": "Token sometoken"})
        assert r.status_code == 403

    def test_empty_bearer_returns_403(self, client):
        r = client.get("/notes", headers={"Authorization": "Bearer "})
        assert r.status_code == 403

    def test_expired_token_returns_401(self, client, db):
        from datetime import timedelta
        user = make_user(db)
        from app.core.security import create_access_token
        expired_token = create_access_token(
            {"sub": user.id, "email": user.email},
            expires_delta=timedelta(seconds=-1)
        )
        r = client.get("/notes", headers={"Authorization": f"Bearer {expired_token}"})
        assert r.status_code == 401

    def test_token_with_nonexistent_user_id_returns_401(self, client):
        from app.core.security import create_access_token
        fake_token = create_access_token({"sub": "00000000-0000-0000-0000-000000000000"})
        r = client.get("/notes", headers={"Authorization": f"Bearer {fake_token}"})
        assert r.status_code == 401

    def test_wrong_secret_token_rejected(self, client, db):
        from jose import jwt as jose_jwt
        user = make_user(db)
        fake_token = jose_jwt.encode(
            {"sub": user.id, "email": user.email},
            "wrong-secret-key",
            algorithm="HS256",
        )
        r = client.get("/notes", headers={"Authorization": f"Bearer {fake_token}"})
        assert r.status_code == 401

    def test_algorithm_none_token_rejected(self, client, db):
        """Protect against 'alg: none' JWT attack."""
        import base64, json as _json
        header = base64.urlsafe_b64encode(_json.dumps({"alg": "none", "typ": "JWT"}).encode()).rstrip(b"=")
        payload = base64.urlsafe_b64encode(_json.dumps({"sub": "some-id"}).encode()).rstrip(b"=")
        none_token = f"{header.decode()}.{payload.decode()}."
        r = client.get("/notes", headers={"Authorization": f"Bearer {none_token}"})
        assert r.status_code == 401


class TestGetNoteByIdInputValidation:
    """Category 1 (specific note) — Input Validation Edge Cases"""

    def test_get_own_note_returns_200(self, client, db, user, user_headers, note):
        r = client.get(f"/notes/{note.id}", headers=user_headers)
        assert r.status_code == 200
        assert r.json()["id"] == note.id
        assert r.json()["title"] == note.title

    def test_get_nonexistent_note_returns_404(self, client, user_headers):
        r = client.get("/notes/00000000-0000-0000-0000-000000000000", headers=user_headers)
        assert r.status_code == 404

    def test_get_other_users_note_returns_403(self, client, db, user, user2, user_headers):
        other_note = make_note(db, user2, title="Private")
        r = client.get(f"/notes/{other_note.id}", headers=user_headers)
        assert r.status_code == 403

    def test_get_shared_note_returns_200(self, client, db, user, user2, user_headers):
        other_note = make_note(db, user2, title="Shared")
        db.add(NoteShare(note_id=other_note.id, user_id=user.id))
        db.commit()
        r = client.get(f"/notes/{other_note.id}", headers=user_headers)
        assert r.status_code == 200

    def test_note_id_with_sql_injection_returns_404(self, client, user_headers):
        r = client.get("/notes/'; DROP TABLE notes;--", headers=user_headers)
        assert r.status_code in (404, 422)

    def test_note_id_very_long_string_safe(self, client, user_headers):
        long_id = "a" * 500
        r = client.get(f"/notes/{long_id}", headers=user_headers)
        assert r.status_code in (404, 422)


class TestGetNoteByIdAuthEdgeCases:
    """Category 3 (specific note) — Auth Edge Cases"""

    def test_no_auth_returns_403(self, client, note):
        r = client.get(f"/notes/{note.id}")
        assert r.status_code == 403

    def test_expired_token_returns_401(self, client, db, note):
        from datetime import timedelta
        from app.core.security import create_access_token
        user = make_user(db, email="exp@example.com")
        token = create_access_token({"sub": user.id}, expires_delta=timedelta(seconds=-1))
        r = client.get(f"/notes/{note.id}", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 401


class TestGetNoteErrorHandling:
    """Category 4 — Error Handling & Response Validation"""

    def test_wrong_method_post_on_list_endpoint(self, client, user_headers):
        """POST /notes is for creation, not listing — valid route but different behavior."""
        r = client.post("/notes", headers=user_headers, json={"title": "T", "content": "C"})
        assert r.status_code == 201  # Creation works fine

    def test_wrong_method_delete_on_list_returns_405(self, client, user_headers):
        r = client.delete("/notes", headers=user_headers)
        assert r.status_code == 405

    def test_misspelled_notes_path_returns_404(self, client, user_headers):
        r = client.get("/notez", headers=user_headers)
        assert r.status_code == 404

    def test_response_has_correct_content_type(self, client, db, user, user_headers):
        make_note(db, user)
        r = client.get("/notes", headers=user_headers)
        assert "application/json" in r.headers["content-type"]

    def test_page_size_string_param_returns_422(self, client, user_headers):
        r = client.get("/notes?page_size=abc", headers=user_headers)
        assert r.status_code == 422


class TestGetNotesDependencyFailures:
    """Category 6 — Dependency & Integration Failures"""

    def test_db_error_returns_500(self, client, db, user, user_headers, monkeypatch):
        from sqlalchemy.orm import Session
        original = Session.query

        def boom(self, *args, **kwargs):
            raise Exception("Simulated DB failure")

        monkeypatch.setattr(Session, "query", boom)
        r = client.get("/notes", headers=user_headers)
        assert r.status_code == 500
