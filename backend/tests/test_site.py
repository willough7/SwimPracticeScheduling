"""Tests for the production site (app/site.py): the API under /api, and the
built frontend for everything else. These use a tiny fake frontend instead of
a real `npm run build`."""

import pytest
from fastapi.testclient import TestClient

from app.site import create_site


@pytest.fixture
def site_client(tmp_path) -> TestClient:
    (tmp_path / "index.html").write_text("<!doctype html><title>Swim</title>")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "app.js").write_text("console.log('hi')")
    return TestClient(create_site(tmp_path))


def test_root_serves_the_frontend(site_client):
    response = site_client.get("/")

    assert response.status_code == 200
    assert "<title>Swim</title>" in response.text

def test_frontend_files_are_served(site_client):
    response = site_client.get("/assets/app.js")

    assert response.status_code == 200
    assert "console.log" in response.text

def test_api_is_under_api(site_client):
    assert site_client.get("/api/health").json() == {"status": "ok"}
    assert site_client.get("/api/swimmers").json() == []

def test_api_paths_without_api_are_not_the_api(site_client):
    # /swimmers isn't an API route here: it's looked up as a frontend file
    assert site_client.get("/swimmers").status_code == 404

def test_missing_build_is_a_clear_error(tmp_path):
    with pytest.raises(RuntimeError, match="npm run build"):
        create_site(tmp_path)
