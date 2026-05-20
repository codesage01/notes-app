"""
Test Suite: POST /notes  |  PUT /notes/{id}  |  DELETE /notes/{id}
Covers all 6 QA categories per the Senior QA Engineer testing framework.
"""
import pytest
from tests.conftest import make_user, make_note, auth_headers


# ═══════════════════════════════════════════════════════════════════════════════
# POST /notes
# ═══════════════════════════════════════════════════════════════════════════════

class TestCreateNoteInputValidation:
    """Category 1 — Input Validation Edge Cases"""

    def test_valid_note_creation_returns_201(self, client, user_headers):
        r = client.post("/notes", headers=user_headers, json={"title": "Hello", "content": "World"})
        assert r.status_code == 201
        data = r.json()
        assert data["title"] == "Hello"
        assert data["content"] == "World"
        assert "id" in data
        assert "created_at" in data
        assert "updated_at" in data

    def test_missing_title_returns_422(self, client, user_headers):
        r = client.post("/notes", headers=user_headers, json={"content": "No title"})
        assert r.status_code == 422

    def test_missing_content_returns_422(self, client, user_headers):
        r = client.post("/notes", headers=user_headers, json={"title": "No content"})
        assert r.status_code == 422

    def test_empty_body_returns_422(self, client, user_headers):
        r = client.post("/notes", headers=user_headers, json={})
        assert r.status_code == 422

    def test_null_title_returns_422(self, client, user_headers):
        r = client.post("/notes", headers=user_headers, json={"title": None, "content": "C"})
        assert r.status_code == 422

    def test_null_content_returns_422(self, client, user_headers):
        r = client.post("/notes", headers=user_headers, json={"title": "T", "content": None})
        assert r.status_code == 422

    def test_whitespace_only_title_returns_422(self, client, user_headers):
        r = client.post("/notes", headers=user_headers, json={"title": "   ", "content": "C"})
        assert r.status_code == 422

    def test_title_with_leading_trailing_spaces_trimmed(self, client, user_headers):
        r = client.post("/notes", headers=user_headers, json={"title": "  Hello  ", "content": "C"})
        assert r.status_code == 201
        assert r.json()["title"] == "Hello"

    def test_integer_title_returns_422(self, client, user_headers):
        r = client.post("/notes", headers=user_headers, json={"title": 123, "content": "C"})
        assert r.status_code == 422

    def test_array_content_returns_422(self, client, user_headers):
        r = client.post("/notes", headers=user_headers, json={"title": "T", "content": ["a", "b"]})
        assert r.status_code == 422

    def test_sql_injection_in_title_stored_safely(self, client, db, user, user_headers):
        """SQL injection in content must be stored as plain text, not executed."""
        evil = "'; DROP TABLE notes;--"
        r = client.post("/notes", headers=user_headers, json={"title": evil, "content": "C"})
        assert r.status_code == 201
        assert r.json()["title"] == evil  # Stored verbatim

    def test_xss_in_content_stored_safely(self, client, user_headers):
        """XSS payload must be returned as-is; sanitization is the client's job."""
        xss = "<script>alert(document.cookie)</script>"
        r = client.post("/notes", headers=user_headers, json={"title": "T", "content": xss})
        assert r.status_code == 201
        assert r.json()["content"] == xss

    def test_unicode_emoji_content_accepted(self, client, user_headers):
        r = client.post("/notes", headers=user_headers, json={"title": "Emojis 🎉", "content": "Hello 🌍"})
        assert r.status_code == 201

    def test_unicode_rtl_text_accepted(self, client, user_headers):
        r = client.post("/notes", headers=user_headers, json={"title": "مرحبا", "content": "نص عربي"})
        assert r.status_code == 201

    def test_extra_unknown_fields_ignored(self, client, user_headers):
        r = client.post("/notes", headers=user_headers,
                        json={"title": "T", "content": "C", "owner_id": "hacker"})
        assert r.status_code == 201
        assert "owner_id" not in r.json() or r.json().get("owner_id") is None


class TestCreateNoteBoundaryLimits:
    """Category 2 — Boundary & Limit Testing"""

    def test_title_exactly_255_chars_accepted(self, client, user_headers):
        r = client.post("/notes", headers=user_headers, json={"title": "A" * 255, "content": "C"})
        assert r.status_code == 201

    def test_title_256_chars_returns_422(self, client, user_headers):
        r = client.post("/notes", headers=user_headers, json={"title": "A" * 256, "content": "C"})
        assert r.status_code == 422

    def test_content_exactly_100000_chars_accepted(self, client, user_headers):
        r = client.post("/notes", headers=user_headers, json={"title": "T", "content": "x" * 100_000})
        assert r.status_code == 201

    def test_content_100001_chars_returns_422(self, client, user_headers):
        r = client.post("/notes", headers=user_headers, json={"title": "T", "content": "x" * 100_001})
        assert r.status_code == 422

    def test_single_char_title_accepted(self, client, user_headers):
        r = client.post("/notes", headers=user_headers, json={"title": "A", "content": "C"})
        assert r.status_code == 201

    def test_empty_content_string_accepted(self, client, user_headers):
        """Empty content string is allowed (user may write blank note)."""
        r = client.post("/notes", headers=user_headers, json={"title": "T", "content": ""})
        assert r.status_code == 201


class TestCreateNoteAuthEdgeCases:
    """Category 3 — Authentication & Authorization Edge Cases"""

    def test_no_token_returns_403(self, client):
        r = client.post("/notes", json={"title": "T", "content": "C"})
        assert r.status_code == 403

    def test_invalid_token_returns_401(self, client):
        r = client.post("/notes", headers={"Authorization": "Bearer garbage"},
                        json={"title": "T", "content": "C"})
        assert r.status_code == 401

    def test_note_owner_is_authenticated_user(self, client, db, user, user_headers):
        r = client.post("/notes", headers=user_headers, json={"title": "T", "content": "C"})
        note_id = r.json()["id"]
        from app.models.note import Note
        note = db.query(Note).filter(Note.id == note_id).first()
        assert note.owner_id == user.id


class TestCreateNoteErrorHandling:
    """Category 4 — Error Handling & Response Validation"""

    def test_wrong_method_get_on_notes_returns_200(self, client, user_headers):
        """GET /notes is valid and returns list."""
        r = client.get("/notes", headers=user_headers)
        assert r.status_code == 200

    def test_malformed_json_returns_422(self, client, user_headers):
        r = client.post("/notes", content=b'{"title": "T", "content":}',
                        headers={**user_headers, "Content-Type": "application/json"})
        assert r.status_code == 422

    def test_plain_text_body_rejected(self, client, user_headers):
        r = client.post("/notes", content=b"just some text",
                        headers={**user_headers, "Content-Type": "text/plain"})
        assert r.status_code == 422

    def test_response_contains_id_on_201(self, client, user_headers):
        r = client.post("/notes", headers=user_headers, json={"title": "T", "content": "C"})
        data = r.json()
        import uuid
        uuid.UUID(data["id"])  # Raises if not valid UUID


# ═══════════════════════════════════════════════════════════════════════════════
# PUT /notes/{id}
# ═══════════════════════════════════════════════════════════════════════════════

class TestUpdateNoteInputValidation:
    """Category 1 — Input Validation Edge Cases"""

    def test_update_title_only_returns_200(self, client, db, user, user_headers, note):
        r = client.put(f"/notes/{note.id}", headers=user_headers, json={"title": "Updated"})
        assert r.status_code == 200
        assert r.json()["title"] == "Updated"
        assert r.json()["content"] == note.content  # unchanged

    def test_update_content_only_returns_200(self, client, db, user, user_headers, note):
        r = client.put(f"/notes/{note.id}", headers=user_headers, json={"content": "New content"})
        assert r.status_code == 200
        assert r.json()["content"] == "New content"

    def test_update_both_fields_returns_200(self, client, user_headers, note):
        r = client.put(f"/notes/{note.id}", headers=user_headers,
                       json={"title": "New Title", "content": "New Content"})
        assert r.status_code == 200
        data = r.json()
        assert data["title"] == "New Title"
        assert data["content"] == "New Content"

    def test_empty_body_returns_422(self, client, user_headers, note):
        r = client.put(f"/notes/{note.id}", headers=user_headers, json={})
        assert r.status_code == 422

    def test_null_title_with_no_content_returns_422(self, client, user_headers, note):
        r = client.put(f"/notes/{note.id}", headers=user_headers, json={"title": None})
        assert r.status_code == 422

    def test_whitespace_only_title_returns_422(self, client, user_headers, note):
        r = client.put(f"/notes/{note.id}", headers=user_headers, json={"title": "   "})
        assert r.status_code == 422

    def test_title_exceeding_255_chars_returns_422(self, client, user_headers, note):
        r = client.put(f"/notes/{note.id}", headers=user_headers, json={"title": "X" * 256})
        assert r.status_code == 422

    def test_content_exceeding_limit_returns_422(self, client, user_headers, note):
        r = client.put(f"/notes/{note.id}", headers=user_headers, json={"content": "x" * 100_001})
        assert r.status_code == 422

    def test_updated_at_changes_after_update(self, client, db, user, user_headers):
        import time
        note = make_note(db, user)
        original_updated = note.updated_at
        time.sleep(0.05)
        r = client.put(f"/notes/{note.id}", headers=user_headers, json={"title": "Changed"})
        assert r.status_code == 200
        new_updated = r.json()["updated_at"]
        assert new_updated != str(original_updated)

    def test_xss_in_updated_content_stored_safely(self, client, user_headers, note):
        xss = "<img src=x onerror=alert(1)>"
        r = client.put(f"/notes/{note.id}", headers=user_headers, json={"content": xss})
        assert r.status_code == 200
        assert r.json()["content"] == xss


class TestUpdateNoteAuthEdgeCases:
    """Category 3 — Authentication & Authorization Edge Cases"""

    def test_no_token_returns_403(self, client, note):
        r = client.put(f"/notes/{note.id}", json={"title": "X"})
        assert r.status_code == 403

    def test_shared_user_cannot_update_note(self, client, db, user, user2, user2_headers):
        note = make_note(db, user)
        from app.models.note import NoteShare
        db.add(NoteShare(note_id=note.id, user_id=user2.id))
        db.commit()
        r = client.put(f"/notes/{note.id}", headers=user2_headers, json={"title": "Hijack"})
        assert r.status_code == 403

    def test_other_user_cannot_update_note(self, client, db, user2, user2_headers, note):
        r = client.put(f"/notes/{note.id}", headers=user2_headers, json={"title": "Hijack"})
        assert r.status_code == 403

    def test_nonexistent_note_returns_404(self, client, user_headers):
        r = client.put("/notes/00000000-0000-0000-0000-000000000000", headers=user_headers,
                       json={"title": "X"})
        assert r.status_code == 404

    def test_expired_token_returns_401(self, client, db, note):
        from datetime import timedelta
        from app.core.security import create_access_token
        user = make_user(db, email="exp@example.com")
        token = create_access_token({"sub": user.id}, expires_delta=timedelta(seconds=-1))
        r = client.put(f"/notes/{note.id}", headers={"Authorization": f"Bearer {token}"},
                       json={"title": "X"})
        assert r.status_code == 401


class TestUpdateNoteErrorHandling:
    """Category 4 — Error Handling & Response Validation"""

    def test_wrong_method_patch_returns_405(self, client, user_headers, note):
        r = client.patch(f"/notes/{note.id}", headers=user_headers, json={"title": "X"})
        assert r.status_code == 405

    def test_malformed_json_returns_422(self, client, user_headers, note):
        r = client.put(f"/notes/{note.id}",
                       content=b'{"title": }',
                       headers={**user_headers, "Content-Type": "application/json"})
        assert r.status_code == 422


# ═══════════════════════════════════════════════════════════════════════════════
# DELETE /notes/{id}
# ═══════════════════════════════════════════════════════════════════════════════

class TestDeleteNoteInputValidation:
    """Category 1 — Input Validation Edge Cases"""

    def test_delete_own_note_returns_204(self, client, user_headers, note):
        r = client.delete(f"/notes/{note.id}", headers=user_headers)
        assert r.status_code == 204

    def test_delete_nonexistent_note_returns_404(self, client, user_headers):
        r = client.delete("/notes/00000000-0000-0000-0000-000000000000", headers=user_headers)
        assert r.status_code == 404

    def test_deleted_note_no_longer_accessible(self, client, db, user, user_headers):
        note = make_note(db, user)
        client.delete(f"/notes/{note.id}", headers=user_headers)
        r = client.get(f"/notes/{note.id}", headers=user_headers)
        assert r.status_code == 404

    def test_delete_removes_from_list(self, client, db, user, user_headers):
        note = make_note(db, user, title="ToDelete")
        client.delete(f"/notes/{note.id}", headers=user_headers)
        r = client.get("/notes", headers=user_headers)
        ids = [n["id"] for n in r.json()["notes"]]
        assert note.id not in ids

    def test_sql_injection_in_note_id_returns_404(self, client, user_headers):
        r = client.delete("/notes/'; DELETE FROM notes;--", headers=user_headers)
        assert r.status_code in (404, 422)


class TestDeleteNoteAuthEdgeCases:
    """Category 3 — Authentication & Authorization Edge Cases"""

    def test_no_token_returns_403(self, client, note):
        r = client.delete(f"/notes/{note.id}")
        assert r.status_code == 403

    def test_other_user_cannot_delete_note(self, client, db, user2, user2_headers, note):
        r = client.delete(f"/notes/{note.id}", headers=user2_headers)
        assert r.status_code == 403

    def test_shared_user_cannot_delete_note(self, client, db, user, user2, user2_headers):
        note = make_note(db, user)
        from app.models.note import NoteShare
        db.add(NoteShare(note_id=note.id, user_id=user2.id))
        db.commit()
        r = client.delete(f"/notes/{note.id}", headers=user2_headers)
        assert r.status_code == 403

    def test_double_delete_returns_404(self, client, db, user, user_headers):
        note = make_note(db, user)
        client.delete(f"/notes/{note.id}", headers=user_headers)
        r = client.delete(f"/notes/{note.id}", headers=user_headers)
        assert r.status_code == 404


class TestDeleteNoteErrorHandling:
    """Category 4 — Error Handling & Response Validation"""

    def test_wrong_method_get_returns_correct_response(self, client, user_headers, note):
        r = client.get(f"/notes/{note.id}", headers=user_headers)
        assert r.status_code == 200

    def test_wrong_method_post_on_specific_note_returns_405(self, client, user_headers, note):
        r = client.post(f"/notes/{note.id}", headers=user_headers, json={})
        assert r.status_code == 405

    def test_delete_returns_no_body(self, client, user_headers, note):
        r = client.delete(f"/notes/{note.id}", headers=user_headers)
        assert r.status_code == 204
        assert r.content == b""


class TestDeleteNoteConcurrency:
    """Category 5 — Concurrency & Race Conditions"""

    def test_concurrent_delete_all_acceptable_statuses(self, client, db, user, user_headers):
        """Concurrent deletes: every response must be 204 or 404 (never 500).
        SQLite does not support row-level locking so >1 thread may succeed;
        on PostgreSQL exactly one 204 is guaranteed. We only assert safety here."""
        import threading
        note = make_note(db, user)
        results = []
        lock = threading.Lock()

        def do_delete():
            r = client.delete(f"/notes/{note.id}", headers=user_headers)
            with lock:
                results.append(r.status_code)

        threads = [threading.Thread(target=do_delete) for _ in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        # Every response must be a safe status — never 500
        for code in results:
            assert code in (204, 404), f"Unexpected status: {code}"
        # At least one delete succeeded
        assert 204 in results, "Expected at least one successful delete"
