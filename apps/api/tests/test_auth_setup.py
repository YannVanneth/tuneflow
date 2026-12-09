ADMIN = {"email": "admin@example.com", "name": "Admin", "password": "correct horse 1"}


def create_admin(client):
    r = client.post("/api/setup/admin", json=ADMIN)
    assert r.status_code == 201, r.text
    return r


def test_fresh_install_needs_admin(client):
    s = client.get("/api/setup/status").json()
    assert s["needs_admin"] is True and s["completed"] is False


def test_create_admin_logs_in_and_only_once(client):
    create_admin(client)
    me = client.get("/api/auth/me").json()
    assert me["email"] == ADMIN["email"] and me["role"] == "admin"
    assert client.post("/api/setup/admin", json=ADMIN).status_code == 409


def test_login_logout(client):
    create_admin(client)
    client.post("/api/auth/logout")
    assert client.get("/api/auth/me").status_code == 401
    assert client.post("/api/auth/login", json={"email": ADMIN["email"], "password": "bad"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": ADMIN["email"], "password": ADMIN["password"]}).status_code == 200
    assert client.get("/api/auth/me").status_code == 200


def test_settings_require_admin(client):
    assert client.get("/api/settings").status_code == 401
    create_admin(client)
    r = client.put("/api/settings/vast", json={"api_key": "abc"})
    assert r.status_code == 200
    body = client.get("/api/settings").json()
    assert body["groups"]["vast"]["api_key"] == {"is_set": True}
    assert body["status"]["vast"] is True


def test_unknown_group_or_field_is_400_or_404(client):
    create_admin(client)
    assert client.put("/api/settings/nope", json={}).status_code == 404
    assert client.put("/api/settings/vast", json={"x": 1}).status_code == 400


def test_complete_setup(client):
    create_admin(client)
    assert client.post("/api/setup/complete").status_code == 200
    assert client.get("/api/setup/status").json()["completed"] is True


def test_member_cannot_change_settings(client):
    create_admin(client)
    r = client.post("/api/users", json={"email": "m@example.com", "name": "M", "password": "member pass 1"})
    assert r.status_code == 201
    assert r.json()["monthly_budget_usd"] == 20
    client.post("/api/auth/logout")
    client.post("/api/auth/login", json={"email": "m@example.com", "password": "member pass 1"})
    assert client.put("/api/settings/vast", json={"api_key": "x"}).status_code == 403
    assert client.get("/api/settings/status").status_code == 200


def test_admin_updates_member_budget(client):
    create_admin(client)
    uid = client.post("/api/users", json={"email": "m@example.com", "name": "M", "password": "member pass 1"}).json()["id"]
    r = client.patch(f"/api/users/{uid}", json={"monthly_budget_usd": 50})
    assert r.json()["monthly_budget_usd"] == 50
    assert len(client.get("/api/users").json()) == 2


def test_backup_key_download(client, data_dir):
    create_admin(client)
    r = client.get("/api/admin/backup-key")
    assert r.status_code == 200
    assert r.content == (data_dir / "instance.key").read_bytes()


def test_member_forbidden_admin_endpoints(client):
    create_admin(client)
    client.post("/api/users", json={"email": "m@example.com", "name": "M", "password": "member pass 1"})
    client.post("/api/auth/logout")
    client.post("/api/auth/login", json={"email": "m@example.com", "password": "member pass 1"})
    for method, path in [("get", "/api/users"), ("get", "/api/settings"),
                         ("get", "/api/admin/backup-key"), ("post", "/api/settings/vast/test")]:
        assert getattr(client, method)(path).status_code == 403, path


def test_admin_cannot_delete_self(client):
    me = create_admin(client).json()
    assert client.delete(f"/api/users/{me['id']}").status_code == 400
