import os
import tempfile
from pathlib import Path

import pytest

# Use an isolated temporary SQLite database before importing the Flask app.
_TEST_DB = Path(tempfile.gettempdir()) / f"rawstock_test_{os.getpid()}.db"
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB}"
os.environ["SECRET_KEY"] = "test-secret-key"

from app import app, credit_balance, is_safe_next  # noqa: E402
from models import Content, User, db  # noqa: E402


@pytest.fixture()
def client():
    app.config["TESTING"] = True
    with app.app_context():
        db.drop_all()
        db.create_all()
    with app.test_client() as test_client:
        yield test_client
    with app.app_context():
        db.session.remove()
        db.drop_all()


def _signup(client, name="Alice", email="alice@example.com", password="password123"):
    return client.post(
        "/signup",
        data={"name": name, "email": email, "password": password},
        follow_redirects=True,
    )


def test_public_browse_routes(client):
    assert client.get("/").status_code == 200
    assert client.get("/explore").status_code == 200


def test_gated_routes_redirect_when_logged_out(client):
    upload_resp = client.get("/upload")
    assert upload_resp.status_code == 302
    assert "/login" in upload_resp.headers["Location"]

    download_resp = client.get("/download/1")
    assert download_resp.status_code == 302
    assert "/login" in download_resp.headers["Location"]


def test_is_safe_next():
    assert is_safe_next("/upload") is True
    assert is_safe_next("//evil.com") is False
    assert is_safe_next("https://evil.com") is False
    assert is_safe_next("") is False


def test_signup_grants_initial_credit_and_blocks_duplicate_email(client):
    resp = _signup(client)
    assert resp.status_code == 200
    with app.app_context():
        user = User.query.filter_by(email="alice@example.com").first()
        assert user is not None
        assert credit_balance(user.id) == 1.0

    dup_resp = _signup(client, name="Alice 2")
    assert dup_resp.status_code == 200
    assert b"already exists" in dup_resp.data


def test_blog_upload_credit_dedup_and_download(client):
    _signup(client)

    # Upload a blog post with a specific upload_token.
    resp = client.post(
        "/upload",
        data={
            "type": "blog",
            "title": "Hello RawStock",
            "license": "CC-BY",
            "body": "First open-source blog post.",
            "upload_token": "tok-123",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"Hello RawStock" in resp.data

    # Re-submitting the same upload_token must not create a duplicate item.
    client.post(
        "/upload",
        data={
            "type": "blog",
            "title": "Hello RawStock",
            "license": "CC-BY",
            "body": "First open-source blog post.",
            "upload_token": "tok-123",
        },
        follow_redirects=True,
    )

    with app.app_context():
        user = User.query.filter_by(email="alice@example.com").first()
        items = Content.query.all()
        assert len(items) == 1
        assert credit_balance(user.id) == 1.5
        item_id = items[0].id

    # Search finds the uploaded post.
    search_resp = client.get("/?q=Hello")
    assert search_resp.status_code == 200
    assert b"Hello RawStock" in search_resp.data

    # Downloading a blog post returns plain text without deducting media credits.
    dl_resp = client.get(f"/download/{item_id}")
    assert dl_resp.status_code == 200
    assert dl_resp.data == b"Hello RawStock\n\nFirst open-source blog post."
    with app.app_context():
        user = User.query.filter_by(email="alice@example.com").first()
        assert credit_balance(user.id) == 1.5
