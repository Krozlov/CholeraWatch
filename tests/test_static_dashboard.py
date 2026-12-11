"""Serving the built dashboard from the API process."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.static_dashboard import mount_dashboard


def _app(tmp_path):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>dashboard</html>")
    (dist / "assets" / "app.js").write_text("console.log(1)")
    (tmp_path / "secret.txt").write_text("nope")
    app = FastAPI()

    @app.get("/api/ping")
    def ping():
        return {"ok": True}

    assert mount_dashboard(app, dist)
    return TestClient(app)


def test_api_routes_still_win(tmp_path):
    c = _app(tmp_path)
    assert c.get("/api/ping").json() == {"ok": True}
    assert c.get("/api/missing").status_code == 404      # unknown API path is not the dashboard


def test_assets_and_client_routes(tmp_path):
    c = _app(tmp_path)
    assert c.get("/assets/app.js").text == "console.log(1)"
    assert "dashboard" in c.get("/").text
    assert "dashboard" in c.get("/trends").text          # client-side route falls back to index.html


def test_no_path_traversal(tmp_path):
    c = _app(tmp_path)
    assert "nope" not in c.get("/../secret.txt").text
    assert "nope" not in c.get("/%2e%2e/secret.txt").text


def test_no_build_mounts_nothing(tmp_path):
    assert mount_dashboard(FastAPI(), tmp_path / "missing") is False
