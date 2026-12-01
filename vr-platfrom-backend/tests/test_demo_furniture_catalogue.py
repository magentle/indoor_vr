"""The runtime catalogue must fail loudly, and must be reloadable in place.

An empty catalogue is indistinguishable from "this build ships no demo rooms",
so the old `return {}` fallback turned a missing or corrupt manifest into rooms
whose baked props had silently stopped being editable — nothing in the logs and
nothing in the UI said so. These tests pin the loud behaviour, the absence of a
sticky bad state, and the reload that replaces the memoised copy.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.demo_catalogue import router as demo_catalogue_router
from app.middleware.auth import get_current_user
from app.services import demo_furniture
from app.services.demo_furniture import (
    DemoCatalogueError,
    _catalogue,
    catalogue_summary,
    demo_units,
    reload_catalogue,
    shell_payload,
)

ENDPOINT = "/api/demo/catalogue/reload"


@pytest.fixture(autouse=True)
def scratch_catalogue(monkeypatch, tmp_path):
    """Point the loader at a scratch manifest and never leave a memoised value."""
    path = tmp_path / "demo_furniture_manifest.json"
    monkeypatch.setattr(demo_furniture, "MANIFEST_PATH", path)
    _catalogue.cache_clear()
    yield path
    _catalogue.cache_clear()


def _write(path: Path, payload) -> None:
    path.write_text(
        payload if isinstance(payload, str) else json.dumps(payload),
        encoding="utf-8",
    )


# --------------------------------------------------------------- fail loudly


def test_missing_catalogue_raises_instead_of_returning_empty(scratch_catalogue):
    assert not scratch_catalogue.exists()

    with pytest.raises(DemoCatalogueError) as caught:
        _catalogue()

    message = str(caught.value)
    assert str(scratch_catalogue) in message
    assert "build_demo_furniture_manifest.py" in message


def test_malformed_json_says_where_it_broke(scratch_catalogue):
    _write(scratch_catalogue, '{"Office": {"items": []},}')

    with pytest.raises(DemoCatalogueError) as caught:
        _catalogue()

    message = str(caught.value)
    assert "not valid JSON" in message
    assert "line 1, column" in message  # a position, not just "something broke"


@pytest.mark.parametrize(
    ("payload", "fragment"),
    [
        ([], "must map scene ids to entries"),
        ({"Office": ["not", "an", "object"]}, "must be an object"),
        ({"Office": {"items": {"0.1": {}}}}, "non-list `items`"),
    ],
)
def test_wrong_shape_raises(scratch_catalogue, payload, fragment):
    _write(scratch_catalogue, payload)

    with pytest.raises(DemoCatalogueError) as caught:
        _catalogue()

    assert fragment in str(caught.value)


def test_readers_do_not_swallow_the_failure(scratch_catalogue):
    """The degraded path used to end in "no units", so pin the propagation."""
    with pytest.raises(DemoCatalogueError):
        demo_units("Office")
    with pytest.raises(DemoCatalogueError):
        shell_payload("Office")


# ------------------------------------------------------------------- reload


def test_reload_replaces_the_memoised_catalogue(scratch_catalogue):
    _write(scratch_catalogue, {"Office": {"items": [{"unitKey": "a"}]}})
    assert list(_catalogue()) == ["Office"]

    _write(scratch_catalogue, {"Bedroom_girl": {"items": []}})
    assert list(_catalogue()) == ["Office"]  # memoised, and that is the point

    assert list(reload_catalogue()) == ["Bedroom_girl"]
    assert list(_catalogue()) == ["Bedroom_girl"]


def test_reload_of_a_broken_file_does_not_stick(scratch_catalogue):
    _write(scratch_catalogue, {"Office": {"items": []}})
    _catalogue()

    scratch_catalogue.unlink()
    with pytest.raises(DemoCatalogueError):
        reload_catalogue()

    # The failure is not memoised, so repairing the file is enough.
    _write(scratch_catalogue, {"Office": {"items": []}})
    assert list(_catalogue()) == ["Office"]


def test_catalogue_summary_counts_scenes_and_units():
    summary = catalogue_summary({"A": {"items": [1, 2, 3]}, "B": {"items": []}})
    assert summary == {"scenes": 2, "units": 3, "sceneIds": ["A", "B"]}


# ----------------------------------------------------------------- endpoint


def _client(*, authenticated: bool) -> TestClient:
    app = FastAPI()
    app.include_router(demo_catalogue_router)
    if authenticated:
        app.dependency_overrides[get_current_user] = lambda: {"userId": "u1"}
    return TestClient(app)


def test_reload_endpoint_requires_a_token(scratch_catalogue):
    assert _client(authenticated=False).post(ENDPOINT).status_code == 401


def test_reload_endpoint_reports_what_it_read(scratch_catalogue):
    _write(
        scratch_catalogue,
        {"Office": {"items": [{"unitKey": "a"}, {"unitKey": "b"}]}},
    )

    response = _client(authenticated=True).post(ENDPOINT)

    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["scenes"] == 1
    assert body["units"] == 2
    assert body["sceneIds"] == ["Office"]
    assert isinstance(body["reloadedAt"], int)


def test_reload_endpoint_reports_a_broken_catalogue_as_503(scratch_catalogue):
    _write(scratch_catalogue, "{ not json")

    response = _client(authenticated=True).post(ENDPOINT)

    assert response.status_code == 503
    assert "not valid JSON" in response.json()["detail"]


def test_endpoint_is_wired_into_the_real_app():
    """The tests above build their own app, so pin the real registration.

    Nothing else exercises `api_router`, and a typo there would leave the
    endpoint reachable in these tests yet missing from the running service.

    A bare `TestClient` is deliberate: used without the context manager the
    lifespan never runs, so this needs no database. And since FastAPI 0.141
    resolves included routers lazily, inspecting the route table proves
    nothing — the request itself is the check. The bogus path is the control
    that tells "auth rejected" apart from "never registered".
    """
    from app.main import app

    client = TestClient(app)

    assert client.post(ENDPOINT).status_code == 401
    assert client.post("/api/not-a-route").status_code == 404
