from datetime import timedelta

import pytest

from app import cli
from app.api.middleware import SESSION_COOKIE
from app.models.enums import UserRole
from app.services.authentication import MAX_ATTEMPTS
from app.services.errors import InvalidUserError
from app.services.users import UserService
from tests.sample_files import digital_pdf

API = "/api/v1"
PASSWORD = "a long enough password"


@pytest.fixture
def users(sessions):
    with sessions() as session:
        service = UserService(session)
        service.create("Rafi", PASSWORD, UserRole.EDITOR)
        yield service


def login(client, username="rafi", password=PASSWORD):
    return client.post(f"{API}/auth/login", data={"username": username, "password": password})


def error_code(response):
    return response.json()["error"]["code"]


def test_every_endpoint_needs_a_sign_in(stranger):
    public = {f"{API}/health", f"{API}/health/live", f"{API}/auth/login"}
    paths = stranger.app.openapi()["paths"]
    assert public < set(paths)
    for path, methods in paths.items():
        if path in public:
            continue
        for method in methods:
            response = stranger.request(method, path)
            assert response.status_code == 401, (method, path)
            assert error_code(response) == "not_signed_in"
            assert response.headers["WWW-Authenticate"] == "Bearer"


def test_public_pages(stranger):
    assert stranger.get("/docs").status_code == 200
    assert stranger.get(f"{API}/health/live").status_code == 200


def test_upload_of_a_stranger_is_not_read(stranger):
    """Anybody could otherwise fill the disk with temporary files."""
    asked_for_body = False
    messages = []

    async def receive():
        nonlocal asked_for_body
        asked_for_body = True
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        messages.append(message)

    scope = {
        "type": "http",
        "method": "POST",
        "path": f"{API}/documents",
        "query_string": b"",
        "headers": [(b"content-type", b"multipart/form-data; boundary=x")],
    }
    stranger.portal.call(stranger.app, scope, receive, send)
    assert messages[0]["status"] == 401
    assert not asked_for_body


def test_token_and_cookie(stranger, users):
    response = login(stranger, "  RAFI ")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["user"]["username"] == "rafi"
    cookie = response.headers["set-cookie"]
    assert "HttpOnly" in cookie and "SameSite=lax" in cookie
    # The cookie alone, as when a link is opened in the browser.
    assert stranger.get(f"{API}/auth/me").json()["username"] == "rafi"
    stranger.cookies.clear()
    assert stranger.get(f"{API}/auth/me").status_code == 401
    headers = {"Authorization": f"Bearer {body['access_token']}"}
    assert stranger.get(f"{API}/auth/me", headers=headers).json()["role"] == "editor"


def test_logout_ends_the_session(stranger, users):
    token = login(stranger).json()["access_token"]
    assert stranger.post(f"{API}/auth/logout").status_code == 204
    assert SESSION_COOKIE not in stranger.cookies
    headers = {"Authorization": f"Bearer {token}"}
    assert stranger.get(f"{API}/auth/me", headers=headers).status_code == 401


def test_other_websites_cannot_use_the_cookie(stranger, users):
    login(stranger)
    url = f"{API}/auth/logout"
    for origin in ("https://evil.example", "null", "http://["):
        response = stranger.post(url, headers={"Origin": origin})
        assert (response.status_code, error_code(response)) == (403, "untrusted_origin")
    assert stranger.post(url, headers={"Origin": "http://localhost:3000"}).status_code == 204
    login(stranger)
    assert stranger.post(url, headers={"Origin": "http://testserver"}).status_code == 204


def test_expired_session(stranger, add_user):
    headers = add_user(lifetime=timedelta(seconds=-1))
    assert stranger.get(f"{API}/auth/me", headers=headers).status_code == 401


def test_wrong_name_and_wrong_password_look_the_same(stranger, users):
    wrong_password = login(stranger, password="something else")
    wrong_name = login(stranger, username="nobody")
    assert wrong_password.status_code == wrong_name.status_code == 401
    assert wrong_password.json() == wrong_name.json()


def test_guessing_is_stopped(stranger, users):
    for _ in range(MAX_ATTEMPTS):
        assert login(stranger, password="guess").status_code == 401
    # Also with the right password, or the answer would tell that it is right.
    response = login(stranger)
    assert (response.status_code, error_code(response)) == (429, "too_many_attempts")
    assert login(stranger, username="somebody-else").status_code == 401


def test_success_forgets_failed_attempts(stranger, users):
    for _ in range(2):
        for _ in range(MAX_ATTEMPTS - 1):
            login(stranger, password="guess")
        assert login(stranger).status_code == 200


def test_odd_input_is_refused_politely(stranger, users):
    assert login(stranger, username="a\x00b").status_code in (401, 422)
    assert login(stranger, username="x" * 500).status_code in (401, 422)
    assert login(stranger, password="x" * 5000).status_code in (401, 422)


def test_viewer_can_look_but_not_change(tmp_path, stranger, add_user):
    stranger.headers.update(add_user("guest", UserRole.VIEWER))
    assert stranger.get(f"{API}/documents").status_code == 200
    file = digital_pdf(tmp_path / "a.pdf").read_bytes()
    response = stranger.post(f"{API}/documents", files={"files": ("a.pdf", file)})
    assert (response.status_code, error_code(response)) == (403, "read_only_user")
    assert stranger.post(f"{API}/auth/logout").status_code == 204


def test_disabled_user_and_new_password(stranger, users):
    login(stranger)
    users.set_active("rafi", False)
    assert stranger.get(f"{API}/auth/me").status_code == 401
    assert login(stranger).status_code == 401
    users.set_active("rafi", True)
    assert login(stranger).status_code == 200
    users.set_password("rafi", "another long password")
    assert stranger.get(f"{API}/auth/me").status_code == 401
    assert login(stranger).status_code == 401
    assert login(stranger, password="another long password").status_code == 200


def test_user_rules(users):
    for name, password in (("rafi", PASSWORD), ("a b", PASSWORD), ("new", "short")):
        with pytest.raises(InvalidUserError):
            users.create(name, password, UserRole.EDITOR)


def test_command_line(sessions, stranger, monkeypatch, capsys):
    monkeypatch.setattr(cli, "getpass", lambda _: PASSWORD)
    assert cli.main(["create-user", "dana", "--role", "viewer"]) == 0
    assert login(stranger, "dana").json()["user"]["role"] == "viewer"
    assert cli.main(["create-user", "dana"]) == 1
    assert "already" in capsys.readouterr().err
    assert cli.main(["disable-user", "dana"]) == 0
    assert login(stranger, "dana").status_code == 401
    assert cli.main(["set-password", "nobody"]) == 1
