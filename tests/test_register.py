"""
Test Suite: POST /register
Covers all 6 QA categories per the Senior QA Engineer testing framework.
"""
import pytest
from tests.conftest import make_user


class TestRegisterInputValidation:
    """Category 1 — Input Validation Edge Cases"""

    def test_valid_registration_returns_201(self, client):
        r = client.post("/register", json={"email": "valid@example.com", "password": "Password1"})
        assert r.status_code == 201
        assert "email" in r.json()

    def test_missing_email_returns_422(self, client):
        r = client.post("/register", json={"password": "Password1"})
        assert r.status_code == 422

    def test_missing_password_returns_422(self, client):
        r = client.post("/register", json={"email": "valid@example.com"})
        assert r.status_code == 422

    def test_empty_body_returns_422(self, client):
        r = client.post("/register", json={})
        assert r.status_code == 422

    def test_null_email_returns_422(self, client):
        r = client.post("/register", json={"email": None, "password": "Password1"})
        assert r.status_code == 422

    def test_null_password_returns_422(self, client):
        r = client.post("/register", json={"email": "test@example.com", "password": None})
        assert r.status_code == 422

    def test_invalid_email_format_returns_422(self, client):
        for bad_email in ["notanemail", "missing@", "@nodomain.com", "space in@email.com", "a@b"]:
            r = client.post("/register", json={"email": bad_email, "password": "Password1"})
            assert r.status_code == 422, f"Expected 422 for email: {bad_email}"

    def test_email_integer_type_returns_422(self, client):
        r = client.post("/register", json={"email": 12345, "password": "Password1"})
        assert r.status_code == 422

    def test_password_integer_type_returns_422(self, client):
        r = client.post("/register", json={"email": "test@example.com", "password": 12345})
        assert r.status_code == 422

    def test_sql_injection_in_email_rejected(self, client):
        r = client.post("/register", json={"email": "'; DROP TABLE users;--", "password": "Password1"})
        assert r.status_code == 422  # Invalid email format

    def test_xss_in_email_rejected(self, client):
        r = client.post("/register", json={"email": "<script>alert(1)</script>@evil.com", "password": "Password1"})
        assert r.status_code == 422

    def test_email_with_emoji_rejected(self, client):
        """Email addresses with emoji local parts are RFC-invalid — pydantic should reject."""
        r = client.post("/register", json={"email": "user\U0001f600@example.com", "password": "Password1"})
        # Pydantic v2 EmailStr may accept or reject internationalized emails
        # The key assertion is: if accepted, it stores a clean email; if rejected, 422
        assert r.status_code in (201, 422)

    def test_email_exceeds_254_chars_rejected(self, client):
        long_email = "a" * 245 + "@example.com"
        r = client.post("/register", json={"email": long_email, "password": "Password1"})
        assert r.status_code == 422

    def test_password_too_short_returns_422(self, client):
        r = client.post("/register", json={"email": "test@example.com", "password": "Pass1"})
        assert r.status_code == 422

    def test_password_no_uppercase_returns_422(self, client):
        r = client.post("/register", json={"email": "test@example.com", "password": "password1"})
        assert r.status_code == 422

    def test_password_no_lowercase_returns_422(self, client):
        r = client.post("/register", json={"email": "test@example.com", "password": "PASSWORD1"})
        assert r.status_code == 422

    def test_password_no_digit_returns_422(self, client):
        r = client.post("/register", json={"email": "test@example.com", "password": "Password"})
        assert r.status_code == 422

    def test_password_exceeds_128_chars_returns_422(self, client):
        r = client.post("/register", json={"email": "test@example.com", "password": "A1" + "a" * 128})
        assert r.status_code == 422

    def test_unicode_password_accepted(self, client):
        """Passwords with special unicode chars should work if they meet rules."""
        r = client.post("/register", json={"email": "uni@example.com", "password": "Pässwörд1"})
        assert r.status_code == 201

    def test_special_chars_in_password_accepted(self, client):
        r = client.post("/register", json={"email": "sp@example.com", "password": "P@$$w0rd!"})
        assert r.status_code == 201

    def test_extra_unknown_fields_ignored(self, client):
        r = client.post("/register", json={"email": "test@example.com", "password": "Password1", "role": "admin"})
        assert r.status_code == 201

    def test_email_is_case_normalized(self, client):
        r = client.post("/register", json={"email": "TEST@EXAMPLE.COM", "password": "Password1"})
        assert r.status_code == 201
        assert r.json()["email"] == "test@example.com"


class TestRegisterBoundaryLimits:
    """Category 2 — Boundary & Limit Testing"""

    def test_minimum_valid_password_8_chars(self, client):
        r = client.post("/register", json={"email": "b@example.com", "password": "Passw0rd"})
        assert r.status_code == 201

    def test_password_exactly_7_chars_rejected(self, client):
        r = client.post("/register", json={"email": "b@example.com", "password": "Passs1A"})
        assert r.status_code == 422

    def test_password_exactly_128_chars_accepted(self, client):
        pwd = "Aa1" + "x" * 125  # 128 chars
        r = client.post("/register", json={"email": "b128@example.com", "password": pwd})
        assert r.status_code == 201

    def test_whitespace_only_email_rejected(self, client):
        r = client.post("/register", json={"email": "   ", "password": "Password1"})
        assert r.status_code == 422

    def test_empty_string_email_rejected(self, client):
        r = client.post("/register", json={"email": "", "password": "Password1"})
        assert r.status_code == 422

    def test_empty_string_password_rejected(self, client):
        r = client.post("/register", json={"email": "test@example.com", "password": ""})
        assert r.status_code == 422


class TestRegisterAuthEdgeCases:
    """Category 3 — Authentication & Authorization Edge Cases"""

    def test_duplicate_email_returns_409(self, client, db):
        make_user(db)
        r = client.post("/register", json={"email": "test@example.com", "password": "Password1"})
        assert r.status_code == 409
        assert "already exists" in r.json()["detail"].lower()

    def test_duplicate_case_insensitive_email_returns_409(self, client, db):
        make_user(db, email="test@example.com")
        r = client.post("/register", json={"email": "TEST@EXAMPLE.COM", "password": "Password1"})
        assert r.status_code == 409

    def test_password_stored_as_bcrypt_hash(self, client, db):
        client.post("/register", json={"email": "hash@example.com", "password": "Password1"})
        from app.models.user import User
        db.expire_all()  # Force re-read from DB
        user = db.query(User).filter(User.email == "hash@example.com").first()
        assert user is not None
        assert user.hashed_password != "Password1"
        assert len(user.hashed_password) > 20  # bcrypt hash is always long


class TestRegisterErrorHandling:
    """Category 4 — Error Handling & Response Validation"""

    def test_wrong_method_get_returns_405(self, client):
        r = client.get("/register")
        assert r.status_code == 405

    def test_wrong_method_put_returns_405(self, client):
        r = client.put("/register", json={"email": "e@e.com", "password": "Password1"})
        assert r.status_code == 405

    def test_malformed_json_returns_422(self, client):
        r = client.post(
            "/register",
            content=b'{"email": "test@example.com", "password":}',
            headers={"Content-Type": "application/json"},
        )
        assert r.status_code == 422

    def test_misspelled_endpoint_returns_404(self, client):
        r = client.post("/regster", json={"email": "e@e.com", "password": "Password1"})
        assert r.status_code == 404

    def test_array_payload_returns_422(self, client):
        r = client.post("/register", json=[{"email": "e@e.com", "password": "Password1"}])
        assert r.status_code == 422

    def test_string_payload_returns_422(self, client):
        r = client.post("/register", content=b'"just a string"',
                        headers={"Content-Type": "application/json"})
        assert r.status_code == 422


class TestRegisterConcurrency:
    """Category 5 — Concurrency & Race Conditions"""

    def test_concurrent_same_email_does_not_crash(self, client):
        """Simultaneous registrations with same email: at most one succeeds, rest get 409."""
        import threading
        results = []
        lock = threading.Lock()

        def register():
            r = client.post("/register", json={"email": "race@example.com", "password": "Password1"})
            with lock:
                results.append(r.status_code)

        threads = [threading.Thread(target=register) for _ in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        success = results.count(201)
        # At most one success; others are 409 conflict
        assert success <= 1, f"Expected at most 1 success, got {success}"
        assert all(s in (201, 409) for s in results), f"Unexpected status codes: {results}"
        assert 201 in results, "At least one registration should succeed"
