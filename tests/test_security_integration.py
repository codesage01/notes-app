"""
Test Suite: Cross-Cutting Security & Integration Tests
"""
import pytest
from tests.conftest import make_user, make_note, auth_headers
from app.models.note import NoteShare


class TestHorizontalPrivilegeEscalation:
    """Verify users cannot access/modify resources owned by other users."""

    def test_user_a_cannot_read_user_b_note(self, client, db, user, user2, user2_headers):
        note = make_note(db, user, title="Private A")
        r = client.get(f"/notes/{note.id}", headers=user2_headers)
        assert r.status_code == 403

    def test_user_a_cannot_update_user_b_note(self, client, db, user, user2, user2_headers):
        note = make_note(db, user)
        r = client.put(f"/notes/{note.id}", headers=user2_headers, json={"title": "Hijacked"})
        assert r.status_code == 403

    def test_user_a_cannot_delete_user_b_note(self, client, db, user, user2, user2_headers):
        note = make_note(db, user)
        r = client.delete(f"/notes/{note.id}", headers=user2_headers)
        assert r.status_code == 403

    def test_user_a_cannot_share_user_b_note(self, client, db, user, user2, user2_headers):
        note = make_note(db, user)
        r = client.post(f"/notes/{note.id}/share", headers=user2_headers,
                        json={"share_with_email": "anyone@example.com"})
        assert r.status_code == 403


class TestInsecureDirectObjectReference:
    """Ensure IDs cannot be used to access others' data."""

    def test_user2_cannot_access_user1_notes_by_id(self, client, db, user, user2, user2_headers):
        notes = [make_note(db, user, title=f"Note {i}") for i in range(3)]
        for note in notes:
            r = client.get(f"/notes/{note.id}", headers=user2_headers)
            assert r.status_code == 403

    def test_valid_token_wrong_note_owner_returns_403(self, client, db, user, user2, user_headers):
        user2_note = make_note(db, user2, title="Private")
        r = client.put(f"/notes/{user2_note.id}", headers=user_headers, json={"title": "Stolen"})
        assert r.status_code == 403


class TestJWTSecurityAttacks:
    """Validate JWT handling against known attack vectors."""

    def test_none_algorithm_rejected(self, client, db):
        import base64, json as _json
        user = make_user(db)
        header = base64.urlsafe_b64encode(_json.dumps({"alg": "none", "typ": "JWT"}).encode()).rstrip(b"=")
        payload = base64.urlsafe_b64encode(_json.dumps({"sub": user.id, "email": user.email}).encode()).rstrip(b"=")
        token = f"{header.decode()}.{payload.decode()}."
        r = client.get("/notes", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 401

    def test_hs256_token_with_wrong_secret_rejected(self, client, db):
        from jose import jwt as jose_jwt
        user = make_user(db)
        bad_token = jose_jwt.encode({"sub": user.id}, "wrong-secret", algorithm="HS256")
        r = client.get("/notes", headers={"Authorization": f"Bearer {bad_token}"})
        assert r.status_code == 401

    def test_token_missing_sub_claim_rejected(self, client, db):
        make_user(db)
        from app.core.security import create_access_token
        # Token with no "sub" key
        bad_token = create_access_token({"email": "test@example.com"})
        r = client.get("/notes", headers={"Authorization": f"Bearer {bad_token}"})
        assert r.status_code == 401

    def test_jwt_payload_tampering_rejected(self, client, db):
        """Modifying the payload invalidates the signature."""
        import base64, json as _json
        from app.core.config import get_settings
        user = make_user(db)
        from app.core.security import create_access_token
        token = create_access_token({"sub": user.id})
        header, payload, sig = token.split(".")
        # Forge a different user ID in payload
        fake_payload = base64.urlsafe_b64encode(
            _json.dumps({"sub": "fake-user-id", "exp": 9999999999}).encode()
        ).rstrip(b"=").decode()
        forged = f"{header}.{fake_payload}.{sig}"
        r = client.get("/notes", headers={"Authorization": f"Bearer {forged}"})
        assert r.status_code == 401

    def test_token_with_future_exp_not_accepted_with_wrong_sig(self, client, db):
        """Future expiry with tampered signature must still be rejected."""
        from datetime import timedelta, datetime, timezone
        from jose import jwt as jose_jwt
        from app.core.config import get_settings
        settings = get_settings()
        user = make_user(db)
        future_exp = datetime.now(timezone.utc) + timedelta(days=365)
        token = jose_jwt.encode(
            {"sub": user.id, "exp": future_exp},
            "wrong-secret-key",  # Wrong secret
            algorithm="HS256",
        )
        r = client.get("/notes", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 401


class TestPasswordSecurity:
    """Verify password handling security properties."""

    def test_password_not_returned_in_any_response(self, client, db):
        make_user(db)
        r = client.post("/login", json={"email": "test@example.com", "password": "Password1"})
        response_text = r.text
        assert "Password1" not in response_text
        assert "hashed_password" not in response_text

    def test_user_password_not_in_jwt_payload(self, client, db):
        from jose import jwt as jose_jwt
        from app.core.config import get_settings
        settings = get_settings()
        make_user(db)
        r = client.post("/login", json={"email": "test@example.com", "password": "Password1"})
        token = r.json()["access_token"]
        payload = jose_jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        payload_str = str(payload)
        assert "Password1" not in payload_str
        assert "hashed_password" not in payload_str
        assert "password" not in payload_str.lower()

    def test_bcrypt_hash_not_in_jwt(self, client, db):
        from jose import jwt as jose_jwt
        from app.core.config import get_settings
        settings = get_settings()
        user = make_user(db)
        r = client.post("/login", json={"email": "test@example.com", "password": "Password1"})
        token = r.json()["access_token"]
        payload = jose_jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        assert user.hashed_password not in str(payload)


class TestDataIsolation:
    """Verify complete data isolation between users."""

    def test_search_scoped_to_user(self, client, db, user, user2, user_headers, user2_headers):
        make_note(db, user, title="UserOne Secret Alpha", content="user1 data")
        make_note(db, user2, title="UserTwo Secret Beta", content="user2 data")
        r1 = client.get("/search?q=Secret", headers=user_headers)
        r2 = client.get("/search?q=Secret", headers=user2_headers)
        ids1 = {n["id"] for n in r1.json()["notes"]}
        ids2 = {n["id"] for n in r2.json()["notes"]}
        assert ids1.isdisjoint(ids2), "Users should not see each other's notes in search"

    def test_note_lists_are_isolated_between_users(self, client, db, user, user2, user_headers, user2_headers):
        n1 = make_note(db, user, title="User1 Exclusive Note")
        n2 = make_note(db, user2, title="User2 Exclusive Note")
        r1 = client.get("/notes", headers=user_headers)
        r2 = client.get("/notes", headers=user2_headers)
        ids1 = {n["id"] for n in r1.json()["notes"]}
        ids2 = {n["id"] for n in r2.json()["notes"]}
        assert n1.id in ids1
        assert n2.id not in ids1
        assert n2.id in ids2
        assert n1.id not in ids2

    def test_deleting_note_removes_shares(self, client, db, user, user2, user_headers, user2_headers):
        note = make_note(db, user)
        db.add(NoteShare(note_id=note.id, user_id=user2.id))
        db.commit()
        r = client.get(f"/notes/{note.id}", headers=user2_headers)
        assert r.status_code == 200
        client.delete(f"/notes/{note.id}", headers=user_headers)
        r = client.get(f"/notes/{note.id}", headers=user2_headers)
        assert r.status_code == 404


class TestEndToEndWorkflow:
    """Full user journey integration tests."""

    def test_full_workflow_register_login_create_share_read(self, client):
        # Register two users
        r = client.post("/register", json={"email": "alice@example.com", "password": "Password1"})
        assert r.status_code == 201
        r = client.post("/register", json={"email": "bob@example.com", "password": "Password1"})
        assert r.status_code == 201

        # Login as Alice
        r = client.post("/login", json={"email": "alice@example.com", "password": "Password1"})
        assert r.status_code == 200
        alice_headers = {"Authorization": f"Bearer {r.json()['access_token']}"}

        # Login as Bob
        r = client.post("/login", json={"email": "bob@example.com", "password": "Password1"})
        assert r.status_code == 200
        bob_headers = {"Authorization": f"Bearer {r.json()['access_token']}"}

        # Alice creates note
        r = client.post("/notes", headers=alice_headers,
                        json={"title": "Alice's Secret", "content": "Top secret content"})
        assert r.status_code == 201
        note_id = r.json()["id"]

        # Bob cannot read it
        r = client.get(f"/notes/{note_id}", headers=bob_headers)
        assert r.status_code == 403

        # Alice shares with Bob
        r = client.post(f"/notes/{note_id}/share", headers=alice_headers,
                        json={"share_with_email": "bob@example.com"})
        assert r.status_code == 200

        # Now Bob can read it and it shows as shared
        r = client.get(f"/notes/{note_id}", headers=bob_headers)
        assert r.status_code == 200
        assert r.json()["is_shared"] is True

        # Bob CANNOT update Alice's note
        r = client.put(f"/notes/{note_id}", headers=bob_headers, json={"title": "Stolen"})
        assert r.status_code == 403

        # Bob CANNOT delete Alice's note
        r = client.delete(f"/notes/{note_id}", headers=bob_headers)
        assert r.status_code == 403

        # Alice updates note
        r = client.put(f"/notes/{note_id}", headers=alice_headers, json={"content": "Updated"})
        assert r.status_code == 200

        # Alice deletes note
        r = client.delete(f"/notes/{note_id}", headers=alice_headers)
        assert r.status_code == 204

        # Bob can no longer see it
        r = client.get(f"/notes/{note_id}", headers=bob_headers)
        assert r.status_code == 404

    def test_pagination_full_workflow(self, client, db, user, user_headers):
        for i in range(25):
            make_note(db, user, title=f"Note {i:02d}")

        r = client.get("/notes?page=1&page_size=10", headers=user_headers)
        assert r.status_code == 200
        data = r.json()
        assert len(data["notes"]) == 10
        assert data["total"] == 25
        assert data["total_pages"] == 3

        r = client.get("/notes?page=3&page_size=10", headers=user_headers)
        assert len(r.json()["notes"]) == 5

        # No duplicates across pages
        ids_p1 = {n["id"] for n in client.get("/notes?page=1&page_size=10", headers=user_headers).json()["notes"]}
        ids_p2 = {n["id"] for n in client.get("/notes?page=2&page_size=10", headers=user_headers).json()["notes"]}
        ids_p3 = {n["id"] for n in client.get("/notes?page=3&page_size=10", headers=user_headers).json()["notes"]}
        all_ids = ids_p1 | ids_p2 | ids_p3
        assert len(all_ids) == 25
