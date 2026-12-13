from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from content_lab_quick_reel import server


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("QUICK_REEL_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(server, "_llm", lambda: None)  # deterministic fallback, no network
    server._storage.cache_clear()
    return TestClient(server.app)


def test_hooks_branches_and_compose_need_no_account_or_page(client: TestClient) -> None:
    hooks = client.post("/hooks", json={"topic": "crispy potatoes"})
    assert hooks.status_code == 200
    hook = hooks.json()["hooks"][0]

    branches = client.post("/branches", json={"hook": hook, "topic": "crispy potatoes"})
    assert branches.status_code == 200
    body = branches.json()

    composed = client.post(
        "/compose",
        json={
            "hook": hook,
            "branches": body["branches"],
            "selection": body["default_selection"],
            "duration_seconds": 15,
        },
    )
    assert composed.status_code == 200
    assert composed.json()["scenes"]


def test_files_reject_bad_ids_and_report_missing(client: TestClient) -> None:
    assert client.get("/exports/NOT-HEX/file").status_code == 422
    assert client.get("/exports/abcdef0123456789/file").status_code == 404
    assert client.get("/soundtracks/abcdef0123456789/file").status_code == 404
