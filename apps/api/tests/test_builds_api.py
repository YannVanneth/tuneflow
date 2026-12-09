from pathlib import Path

import httpx
import pytest
import respx
from sqlalchemy import select

from tests.fixtures.ingest.make import docx_bytes, pdf_bytes, zip_bomb_docx
from tests.helpers_runs import add_member, login, login_admin, setup_admin
from tuneflow_api.builds.errors import BUILD_ERRORS
from tuneflow_api.ingest import extract as extract_mod
from tuneflow_api.ingest import url_fetch
from tuneflow_api.models import BuildChunk, BuildSource, DatasetBuild
from tuneflow_api.routers import builds as builds_router

LINE = "Our shop opens at nine in the morning and closes at six in the evening on weekdays. "
PUBLIC = "93.184.216.34"


def new_build(client, name: str = "Support handbook") -> dict:
    r = client.post("/api/builds", json={"name": name, "goal": "support_bot"})
    assert r.status_code == 201, r.text
    return r.json()


def add_files(client, build_id: str, *files: tuple[str, bytes]):
    return client.post(f"/api/builds/{build_id}/sources",
                       files=[("files", (name, data, "application/octet-stream")) for name, data in files])


def get_build(client, build_id: str) -> dict:
    r = client.get(f"/api/builds/{build_id}")
    assert r.status_code == 200, r.text
    return r.json()


def by_name(build: dict) -> dict[str, dict]:
    return {s["name"]: s for s in build["sources"]}


def test_create_list_get_and_delete_build(client, data_dir, db):
    setup_admin(client)
    b = new_build(client)
    assert b["status"] == "draft" and b["sources"] == [] and b["n_chunks"] == 0 and b["goal"] == "support_bot"
    second = new_build(client, "Second")
    assert [x["id"] for x in client.get("/api/builds").json()] == [second["id"], b["id"]]  # newest first
    assert client.post("/api/builds", json={"name": "x", "goal": "nonsense"}).status_code == 422

    add_files(client, b["id"], ("notes.md", ("# Hours\n" + LINE * 3).encode()))
    folder = Path(data_dir) / "builds" / b["id"]
    assert any(folder.iterdir())
    assert client.delete(f"/api/builds/{b['id']}").status_code == 204
    assert not folder.exists()
    assert client.get(f"/api/builds/{b['id']}").status_code == 404
    assert db.scalars(select(BuildChunk).where(BuildChunk.build_id == b["id"])).all() == []
    assert db.get(DatasetBuild, b["id"]) is None


def test_files_are_read_into_chunks_and_stored_under_random_names(client, data_dir, db):
    setup_admin(client)
    b = new_build(client)
    r = add_files(client, b["id"], ("../../etc/passwd.md", ("# Hours\n" + LINE * 40).encode()),
                  ("returns.docx", docx_bytes()))
    assert r.status_code == 201, r.text
    assert [s["status"] for s in r.json()] == ["pending", "pending"]
    got = get_build(client, b["id"])
    assert got["status"] == "ready"
    assert all(s["status"] == "ready" and s["n_chars"] > 0 for s in got["sources"])
    assert got["n_chunks"] >= 2
    stored = [s.path for s in db.scalars(select(BuildSource)).all()]
    for p in stored:
        assert Path(p).parent == Path(data_dir) / "builds" / b["id"]
        assert "passwd" not in p and "returns" not in p
    assert "passwd.md" in by_name(got)


def test_scanned_pdf_gets_plain_error_others_continue(client, monkeypatch):
    setup_admin(client)
    monkeypatch.setattr(extract_mod, "MAX_UNCOMPRESSED_BYTES", 2 * 1024 * 1024)
    b = new_build(client)
    r = add_files(
        client, b["id"],
        ("scan.pdf", pdf_bytes(["", "", ""])),
        ("empty.pdf", pdf_bytes([""])),
        ("locked.pdf", pdf_bytes([LINE], password="secret")),
        ("bomb.docx", zip_bomb_docx(3 * 1024 * 1024)),
        ("handbook.pdf", pdf_bytes([LINE, LINE])),
        ("returns.docx", docx_bytes()),
    )
    assert r.status_code == 201, r.text
    got = get_build(client, b["id"])
    s = by_name(got)
    assert s["scan.pdf"]["status"] == "failed" and s["scan.pdf"]["error"] == BUILD_ERRORS["scanned_pdf"]
    assert s["scan.pdf"]["n_pages"] == 3
    assert s["empty.pdf"]["error"] == BUILD_ERRORS["scanned_pdf"]
    assert s["locked.pdf"]["error"] == BUILD_ERRORS["password_protected"]
    assert s["bomb.docx"]["error"] == BUILD_ERRORS["file_too_big"]
    assert s["handbook.pdf"]["status"] == "ready" and s["handbook.pdf"]["n_pages"] == 2
    assert s["returns.docx"]["status"] == "ready"
    assert got["status"] == "ready" and got["n_chunks"] >= 2
    assert got["error"] is None


def test_upload_rejects_unsupported_and_oversized(client, monkeypatch, data_dir):
    setup_admin(client)
    monkeypatch.setattr(builds_router, "MAX_BYTES", 1000)
    b = new_build(client)
    r = add_files(client, b["id"], ("tool.exe", b"MZ..."), ("huge.txt", b"a" * 1001), ("ok.txt", LINE.encode()))
    assert r.status_code == 201, r.text
    s = {x["name"]: x for x in r.json()}
    assert s["tool.exe"]["status"] == "failed" and s["tool.exe"]["error"] == BUILD_ERRORS["unsupported_file"]
    assert s["huge.txt"]["status"] == "failed" and s["huge.txt"]["error"] == BUILD_ERRORS["file_too_big"]
    got = by_name(get_build(client, b["id"]))
    assert got["ok.txt"]["status"] == "ready"
    files = list((Path(data_dir) / "builds" / b["id"]).iterdir())
    assert len(files) == 1  # refused files are not kept
    assert client.post(f"/api/builds/{b['id']}/sources").status_code == 422  # no files at all


def test_member_cannot_see_others_builds(client):
    setup_admin(client)
    add_member(client, "a@example.com")
    add_member(client, "b@example.com")
    login(client, "a@example.com")
    mine = new_build(client, "A's build")
    login(client, "b@example.com")
    assert client.get("/api/builds").json() == []
    bid = mine["id"]
    assert client.get(f"/api/builds/{bid}").status_code == 404
    assert client.delete(f"/api/builds/{bid}").status_code == 404
    assert add_files(client, bid, ("x.txt", b"hello")).status_code == 404
    assert client.post(f"/api/builds/{bid}/sources/url", json={"url": "https://public.example/"}).status_code == 404
    login_admin(client)
    assert [x["id"] for x in client.get("/api/builds").json()] == [bid]
    assert get_build(client, bid)["name"] == "A's build"
    client.post("/api/auth/logout")
    assert client.get("/api/builds").status_code == 401


def test_removing_source_removes_chunks(client, db):
    setup_admin(client)
    b = new_build(client)
    r = add_files(client, b["id"], ("one.md", ("# One\n" + LINE * 30).encode()),
                  ("two.md", ("# Two\n" + LINE * 30).encode()))
    one, two = r.json()
    before = get_build(client, b["id"])["n_chunks"]
    path = db.get(BuildSource, one["id"]).path
    assert Path(path).exists()
    assert client.delete(f"/api/builds/{b['id']}/sources/{one['id']}").status_code == 204
    db.expire_all()
    assert db.scalars(select(BuildChunk).where(BuildChunk.source_id == one["id"])).all() == []
    assert db.scalars(select(BuildChunk).where(BuildChunk.source_id == two["id"])).all() != []
    assert not Path(path).exists()
    after = get_build(client, b["id"])
    assert 0 < after["n_chunks"] < before and after["status"] == "ready"
    assert [s["id"] for s in after["sources"]] == [two["id"]]
    assert client.delete(f"/api/builds/{b['id']}/sources/{one['id']}").status_code == 404
    # Removing the last file takes the build back to adding files.
    assert client.delete(f"/api/builds/{b['id']}/sources/{two['id']}").status_code == 204
    assert get_build(client, b["id"])["status"] == "draft"


def test_files_cannot_change_while_examples_are_being_made(client, db):
    setup_admin(client)
    b = new_build(client)
    src = add_files(client, b["id"], ("one.md", LINE.encode())).json()[0]
    row = db.get(DatasetBuild, b["id"])
    row.status = "generating"
    db.commit()
    r = add_files(client, b["id"], ("two.md", LINE.encode()))
    assert r.status_code == 409 and "." in r.json()["detail"]
    assert client.delete(f"/api/builds/{b['id']}/sources/{src['id']}").status_code == 409
    assert client.post(f"/api/builds/{b['id']}/sources/url", json={"url": "https://public.example/"}).status_code == 409


@pytest.fixture()
def dns(monkeypatch):
    table = {"public.example": [PUBLIC], "inside.example": ["10.0.0.5"], "localhost": ["127.0.0.1"]}

    async def fake_resolve(host: str, port: int) -> list[str]:
        if host not in table:
            raise OSError("no such host")
        return table[host]

    monkeypatch.setattr(url_fetch, "resolve_host", fake_resolve)
    return table


ARTICLE = ("<html><body><article><h1>Delivery</h1>" + "".join(f"<p>{LINE} Paragraph {i}.</p>" for i in range(6))
           + "</article></body></html>")


@respx.mock
def test_url_source_blocks_private_addresses_and_redirects(client, dns):
    setup_admin(client)
    b = new_build(client)
    respx.get(f"https://{PUBLIC}/redirect").mock(
        return_value=httpx.Response(302, headers={"location": "http://localhost:9000/secret"}))
    good = respx.get(f"https://{PUBLIC}/faq").mock(
        return_value=httpx.Response(200, text=ARTICLE, headers={"content-type": "text/html"}))
    urls = ["http://127.0.0.1/", "http://169.254.169.254/latest/meta-data/", "http://inside.example/",
            "https://public.example/redirect", "http://[::ffff:127.0.0.1]/", "file:///etc/passwd",
            "https://public.example/faq"]
    for url in urls:
        r = client.post(f"/api/builds/{b['id']}/sources/url", json={"url": url})
        assert r.status_code == 201, r.text
        assert r.json()["kind"] == "url" and r.json()["name"] == url
    got = by_name(get_build(client, b["id"]))
    for url in urls[:-1]:
        assert got[url]["status"] == "failed", url
        assert got[url]["error"] == BUILD_ERRORS["url_blocked"], url
    assert got["https://public.example/faq"]["status"] == "ready"
    assert got["https://public.example/faq"]["n_chars"] > 100
    assert good.calls.last.request.headers["host"] == "public.example"


def test_build_and_source_ids_404_plainly(client):
    setup_admin(client)
    assert client.get("/api/builds/bld_nope").status_code == 404
    b = new_build(client)
    r = client.delete(f"/api/builds/{b['id']}/sources/src_nope")
    assert r.status_code == 404 and r.json()["detail"].endswith(".")


def test_files_left_reading_by_a_restart_are_read_again(client, data_dir, db):
    from datetime import UTC, datetime, timedelta

    setup_admin(client)
    b = new_build(client)
    path = Path(data_dir) / "builds" / b["id"] / "src_stuck.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# Hours\n" + LINE * 5)
    db.add(BuildSource(id="src_stuck", build_id=b["id"], kind="file", name="hours.md", path=str(path),
                       status="extracting", created_at=datetime.now(UTC) - timedelta(minutes=10)))
    db.get(DatasetBuild, b["id"]).status = "extracting"
    db.commit()
    client.get(f"/api/builds/{b['id']}")  # notices the stuck file and reads it again after answering
    got = get_build(client, b["id"])
    assert got["status"] == "ready" and got["sources"][0]["status"] == "ready" and got["n_chunks"] == 1
