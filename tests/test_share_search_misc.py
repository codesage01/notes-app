"""
Test Suite: POST /notes/{id}/share  |  GET /search  |  GET /about  |  GET /openapi.json
Covers all 6 QA categories per the Senior QA Engineer testing framework.
"""
import pytest
from tests.conftest import make_user, make_note, auth_headers
from app.models.note import NoteShare


# ═══════════════════════════════════════════════════════════════════════════════
# POST /notes/{id}/share
# ═══════════════════════════════════════════════════════════════════════════════

class TestShareNoteInputValidation:
    """Category 1 — Input Validation Edge Cases"""

    def test_valid_share_returns_200(self, client, db, user, user2, user_headers, note):
        r = client.post(f"/notes/{note.id}/share", headers=user_headers,
                        json={"share_with_email": user2.email})
        assert r.status_code == 200
        assert "shared" in r.json()["message"].lower()

    def test_shared_user_can_access_note(self, client, db, user, user2, user_headers, user2_headers, note):
        client.post(f"/notes/{note.id}/share", headers=user_headers,
                    json={"share_with_email": user2.email})
        r = client.get(f"/notes/{note.id}", headers=user2_headers)
        assert r.status_code == 200

    def test_missing_share_with_email_returns_422(self, client, user_headers, note):
        r = client.post(f"/notes/{note.id}/share", headers=user_headers, json={})
        assert r.status_code == 422

    def test_invalid_email_format_returns_422(self, client, user_headers, note):
        for bad in ["notanemail", "a@", "@b.com", ""]:
            r = client.post(f"/notes/{note.id}/share", headers=user_headers,
                            json={"share_with_email": bad})
            assert r.status_code == 422, f"Expected 422 for: {bad!r}"

    def test_share_with_nonexistent_user_returns_404(self, client, user_headers, note):
        r = client.post(f"/notes/{note.id}/share", headers=user_headers,
                        json={"share_with_email": "ghost@example.com"})
        assert r.status_code == 404

    def test_share_with_self_returns_400(self, client, user, user_headers, note):
        r = client.post(f"/notes/{note.id}/share", headers=user_headers,
                        json={"share_with_email": user.email})
        assert r.status_code == 400

    def test_duplicate_share_returns_200_idempotent(self, client, db, user, user2, user_headers, note):
        client.post(f"/notes/{note.id}/share", headers=user_headers,
                    json={"share_with_email": user2.email})
        r = client.post(f"/notes/{note.id}/share", headers=user_headers,
                        json={"share_with_email": user2.email})
        assert r.status_code == 200
        assert "already" in r.json()["message"].lower()

    def test_share_nonexistent_note_returns_404(self, client, user_headers):
        r = client.post("/notes/00000000-0000-0000-0000-000000000000/share",
                        headers=user_headers, json={"share_with_email": "a@b.com"})
        assert r.status_code == 404

    def test_sql_injection_in_email_rejected(self, client, user_headers, note):
        r = client.post(f"/notes/{note.id}/share", headers=user_headers,
                        json={"share_with_email": "'; DROP TABLE users;--"})
        assert r.status_code == 422

    def test_null_email_returns_422(self, client, user_headers, note):
        r = client.post(f"/notes/{note.id}/share", headers=user_headers,
                        json={"share_with_email": None})
        assert r.status_code == 422

    def test_email_case_insensitive_share(self, client, db, user, user_headers, note):
        user2 = make_user(db, email="upper@example.com")
        r = client.post(f"/notes/{note.id}/share", headers=user_headers,
                        json={"share_with_email": "UPPER@EXAMPLE.COM"})
        assert r.status_code == 200


class TestShareNoteAuthEdgeCases:
    """Category 3 — Authentication & Authorization Edge Cases"""

    def test_no_token_returns_403(self, client, note):
        r = client.post(f"/notes/{note.id}/share", json={"share_with_email": "a@b.com"})
        assert r.status_code == 403

    def test_non_owner_cannot_share_note(self, client, db, user, user2, user2_headers, note):
        """User2 does not own the note, must get 403."""
        r = client.post(f"/notes/{note.id}/share", headers=user2_headers,
                        json={"share_with_email": "anyone@example.com"})
        assert r.status_code == 403

    def test_shared_user_cannot_reshare_note(self, client, db, user, user2, user2_headers):
        note = make_note(db, user)
        db.add(NoteShare(note_id=note.id, user_id=user2.id))
        db.commit()
        user3 = make_user(db, email="user3@example.com")
        r = client.post(f"/notes/{note.id}/share", headers=user2_headers,
                        json={"share_with_email": user3.email})
        assert r.status_code == 403

    def test_invalid_token_returns_401(self, client, note):
        r = client.post(f"/notes/{note.id}/share",
                        headers={"Authorization": "Bearer garbage"},
                        json={"share_with_email": "a@b.com"})
        assert r.status_code == 401


class TestShareNoteErrorHandling:
    """Category 4 — Error Handling & Response Validation"""

    def test_wrong_method_get_on_share_returns_405(self, client, user_headers, note):
        r = client.get(f"/notes/{note.id}/share", headers=user_headers)
        assert r.status_code == 405

    def test_malformed_json_returns_422(self, client, user_headers, note):
        r = client.post(f"/notes/{note.id}/share",
                        content=b'{"share_with_email":}',
                        headers={**user_headers, "Content-Type": "application/json"})
        assert r.status_code == 422

    def test_share_does_not_create_duplicate_db_entries(self, client, db, user, user2, user_headers, note):
        client.post(f"/notes/{note.id}/share", headers=user_headers,
                    json={"share_with_email": user2.email})
        client.post(f"/notes/{note.id}/share", headers=user_headers,
                    json={"share_with_email": user2.email})
        count = db.query(NoteShare).filter(
            NoteShare.note_id == note.id,
            NoteShare.user_id == user2.id,
        ).count()
        assert count == 1


# ═══════════════════════════════════════════════════════════════════════════════
# GET /search?q=keyword
# ═══════════════════════════════════════════════════════════════════════════════

class TestSearchInputValidation:
    """Category 1 — Input Validation Edge Cases"""

    def test_valid_search_returns_200(self, client, db, user, user_headers):
        make_note(db, user, title="Python Tips", content="Use list comprehensions")
        r = client.get("/search?q=python", headers=user_headers)
        assert r.status_code == 200
        data = r.json()
        assert data["total"] >= 1
        assert data["query"] == "python"

    def test_search_matches_title(self, client, db, user, user_headers):
        make_note(db, user, title="Unique Title XYZ", content="nothing special")
        r = client.get("/search?q=XYZ", headers=user_headers)
        assert r.json()["total"] == 1

    def test_search_matches_content(self, client, db, user, user_headers):
        make_note(db, user, title="Generic", content="Unique content ABC123")
        r = client.get("/search?q=ABC123", headers=user_headers)
        assert r.json()["total"] == 1

    def test_search_case_insensitive(self, client, db, user, user_headers):
        make_note(db, user, title="FastAPI Guide", content="hello")
        r = client.get("/search?q=fastapi", headers=user_headers)
        assert r.json()["total"] >= 1

    def test_search_no_results_returns_empty(self, client, db, user, user_headers):
        make_note(db, user, title="Hello", content="World")
        r = client.get("/search?q=zzznomatch", headers=user_headers)
        assert r.status_code == 200
        assert r.json()["total"] == 0

    def test_missing_q_param_returns_422(self, client, user_headers):
        r = client.get("/search", headers=user_headers)
        assert r.status_code == 422

    def test_empty_q_param_returns_422(self, client, user_headers):
        r = client.get("/search?q=", headers=user_headers)
        assert r.status_code == 422

    def test_search_does_not_return_other_users_notes(self, client, db, user, user2, user_headers):
        make_note(db, user2, title="Secret XYZ", content="private")
        r = client.get("/search?q=XYZ", headers=user_headers)
        assert r.json()["total"] == 0

    def test_search_returns_shared_notes(self, client, db, user, user2, user_headers):
        note = make_note(db, user2, title="Shared XYZ", content="shared content")
        db.add(NoteShare(note_id=note.id, user_id=user.id))
        db.commit()
        r = client.get("/search?q=XYZ", headers=user_headers)
        assert r.json()["total"] >= 1

    def test_sql_injection_in_query_returns_empty_or_422(self, client, user_headers):
        r = client.get("/search?q='; DROP TABLE notes;--", headers=user_headers)
        assert r.status_code in (200, 422)
        if r.status_code == 200:
            assert r.json()["total"] == 0

    def test_xss_in_query_echoed_safely(self, client, user_headers):
        r = client.get("/search?q=<script>alert(1)</script>", headers=user_headers)
        assert r.status_code == 200
        assert r.json()["query"] == "<script>alert(1)</script>"

    def test_unicode_query_accepted(self, client, db, user, user_headers):
        make_note(db, user, title="مرحبا", content="عربي")
        r = client.get("/search?q=مرحبا", headers=user_headers)
        assert r.status_code == 200

    def test_emoji_query_accepted(self, client, user_headers):
        r = client.get("/search?q=🎉", headers=user_headers)
        assert r.status_code == 200


class TestSearchBoundaryLimits:
    """Category 2 — Boundary & Limit Testing"""

    def test_query_max_200_chars_accepted(self, client, user_headers):
        r = client.get(f"/search?q={'a' * 200}", headers=user_headers)
        assert r.status_code == 200

    def test_query_201_chars_returns_422(self, client, user_headers):
        r = client.get(f"/search?q={'a' * 201}", headers=user_headers)
        assert r.status_code == 422

    def test_single_char_query_accepted(self, client, user_headers):
        r = client.get("/search?q=a", headers=user_headers)
        assert r.status_code == 200


class TestSearchAuthEdgeCases:
    """Category 3 — Authentication & Authorization Edge Cases"""

    def test_no_token_returns_403(self, client):
        r = client.get("/search?q=hello")
        assert r.status_code == 403

    def test_invalid_token_returns_401(self, client):
        r = client.get("/search?q=hello", headers={"Authorization": "Bearer bad"})
        assert r.status_code == 401


class TestSearchErrorHandling:
    """Category 4 — Error Handling & Response Validation"""

    def test_wrong_method_post_returns_405(self, client, user_headers):
        r = client.post("/search", headers=user_headers, json={"q": "hello"})
        assert r.status_code == 405

    def test_response_schema_correct(self, client, db, user, user_headers):
        make_note(db, user, title="Schema Test", content="check it")
        r = client.get("/search?q=Schema", headers=user_headers)
        data = r.json()
        assert "notes" in data
        assert "total" in data
        assert "query" in data
        assert isinstance(data["notes"], list)


# ═══════════════════════════════════════════════════════════════════════════════
# GET /about  &  GET /openapi.json
# ═══════════════════════════════════════════════════════════════════════════════

class TestAboutEndpoint:
    """Full coverage for GET /about"""

    def test_about_returns_200(self, client):
        r = client.get("/about")
        assert r.status_code == 200

    def test_about_has_required_keys(self, client):
        r = client.get("/about")
        data = r.json()
        assert "name" in data
        assert "email" in data
        assert "my_features" in data

    def test_about_name_is_string(self, client):
        r = client.get("/about")
        assert isinstance(r.json()["name"], str)
        assert len(r.json()["name"]) > 0

    def test_about_email_is_valid_format(self, client):
        import re
        r = client.get("/about")
        email = r.json()["email"]
        assert re.match(r"[^@]+@[^@]+\.[^@]+", email), f"Invalid email: {email}"

    def test_about_features_is_dict(self, client):
        r = client.get("/about")
        assert isinstance(r.json()["my_features"], dict)

    def test_about_has_at_least_one_feature(self, client):
        r = client.get("/about")
        assert len(r.json()["my_features"]) >= 1

    def test_about_feature_descriptions_are_nonempty(self, client):
        r = client.get("/about")
        for name, desc in r.json()["my_features"].items():
            assert isinstance(desc, str) and len(desc) > 0, f"Empty description for: {name}"

    def test_wrong_method_post_returns_405(self, client):
        r = client.post("/about")
        assert r.status_code == 405

    def test_about_no_auth_required(self, client):
        """About endpoint must be publicly accessible."""
        r = client.get("/about")
        assert r.status_code == 200


class TestOpenApiEndpoint:
    """Full coverage for GET /openapi.json"""

    def test_openapi_returns_200(self, client):
        r = client.get("/openapi.json")
        assert r.status_code == 200

    def test_openapi_content_type_is_json(self, client):
        r = client.get("/openapi.json")
        assert "application/json" in r.headers["content-type"]

    def test_openapi_has_openapi_version(self, client):
        r = client.get("/openapi.json")
        data = r.json()
        assert "openapi" in data
        assert data["openapi"].startswith("3.")

    def test_openapi_has_info_block(self, client):
        r = client.get("/openapi.json")
        data = r.json()
        assert "info" in data
        assert "title" in data["info"]
        assert "version" in data["info"]

    def test_openapi_has_paths_block(self, client):
        r = client.get("/openapi.json")
        data = r.json()
        assert "paths" in data
        assert len(data["paths"]) > 0

    def test_openapi_exposes_register_path(self, client):
        r = client.get("/openapi.json")
        assert "/register" in r.json()["paths"]

    def test_openapi_exposes_login_path(self, client):
        r = client.get("/openapi.json")
        assert "/login" in r.json()["paths"]

    def test_openapi_exposes_notes_path(self, client):
        r = client.get("/openapi.json")
        assert "/notes" in r.json()["paths"]

    def test_openapi_exposes_search_path(self, client):
        r = client.get("/openapi.json")
        assert "/search" in r.json()["paths"]

    def test_openapi_no_auth_required(self, client):
        r = client.get("/openapi.json")
        assert r.status_code == 200

    def test_wrong_method_post_returns_405(self, client):
        r = client.post("/openapi.json")
        assert r.status_code == 405
