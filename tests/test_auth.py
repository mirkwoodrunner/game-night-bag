from app import auth


def test_healthz_without_login(client):
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.data == b"ok"


def test_pages_redirect_to_login(client):
    for path in ("/", "/bag", "/decks", "/games"):
        r = client.get(path)
        assert r.status_code == 302
        assert "/login" in r.headers["Location"]


def test_login_page_and_manifest_are_public(client):
    assert client.get("/login").status_code == 200
    r = client.get("/manifest.webmanifest")
    assert r.status_code == 200
    assert r.json["start_url"] == "/bag"


def test_wrong_password(client):
    r = client.post("/login", data={"password": "nope"})
    assert b"Wrong password" in r.data
    assert client.get("/bag").status_code == 302


def test_right_password_and_next(client):
    r = client.post("/login?next=/games", data={"password": "hunter2"})
    assert r.status_code == 302
    assert r.headers["Location"] == "/games"
    assert client.get("/bag").status_code == 200


def test_next_cannot_leave_site(client):
    r = client.post("/login?next=//evil.example", data={"password": "hunter2"})
    assert r.headers["Location"] == "/"


def test_empty_app_password_never_logs_in(app, client):
    app.config["APP_PASSWORD"] = ""
    client.post("/login", data={"password": ""})
    assert client.get("/bag").status_code == 302


def test_lockout_after_ten_failures(client):
    for _ in range(10):
        client.post("/login", data={"password": "nope"})
    r = client.post("/login", data={"password": "hunter2"})
    assert r.status_code == 429
    assert client.get("/bag").status_code == 302


def test_lockout_expires_after_window():
    auth.reset_failures()
    for _ in range(10):
        auth.record_failure(now=1000)
    assert auth.is_locked_out(now=1000 + 60)
    assert not auth.is_locked_out(now=1000 + auth.WINDOW_SECONDS + 1)


def test_logout(logged_in):
    assert logged_in.get("/bag").status_code == 200
    logged_in.post("/logout")
    assert logged_in.get("/bag").status_code == 302


def test_nav_marks_current_tab_and_sync_has_logout(logged_in):
    html = logged_in.get("/games").get_data(as_text=True)
    assert '<a href="/games" aria-current="page">Games</a>' in html
    assert '<a href="/sync">Sync</a>' in html
    assert 'action="/logout"' not in html
    sync = logged_in.get("/sync").get_data(as_text=True)
    assert 'action="/logout"' in sync
    assert '<a href="/sync" aria-current="page">Sync</a>' in sync


def test_nav_hidden_when_logged_out(client):
    assert 'class="tabs"' not in client.get("/login").get_data(as_text=True)
