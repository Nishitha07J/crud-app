import os
from pathlib import Path

from fastapi.testclient import TestClient

from main import create_app, normalize_database_url


def make_client(tmp_path: Path) -> TestClient:
    test_db_url = os.getenv("TEST_DATABASE_URL")
    if test_db_url:
        app = create_app(database_url=test_db_url)
    else:
        db_file = tmp_path / "test_taskflow.db"
        app = create_app(database_url=f"sqlite:///{db_file}")
    return TestClient(app)


def test_database_url_normalization() -> None:
    assert (
        normalize_database_url("postgres://user:pass@host:5432/db")
        == "postgresql+psycopg://user:pass@host:5432/db"
    )
    assert (
        normalize_database_url("postgresql://user:pass@host:5432/db")
        == "postgresql+psycopg://user:pass@host:5432/db"
    )
    assert (
        normalize_database_url("postgresql+psycopg://user:pass@host:5432/db")
        == "postgresql+psycopg://user:pass@host:5432/db"
    )


def test_workspace_header_required_and_validated(tmp_path: Path) -> None:
    client = make_client(tmp_path)

    missing = client.get("/api/items")
    assert missing.status_code == 400

    too_short = client.get("/api/items", headers={"X-Workspace-Id": "abc"})
    assert too_short.status_code == 400

    invalid_chars = client.get("/api/items", headers={"X-Workspace-Id": "bad workspace!"})
    assert invalid_chars.status_code == 400


def test_health_and_workspace_isolation(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    ws_a = {"X-Workspace-Id": "workspace-alpha-001"}
    ws_b = {"X-Workspace-Id": "workspace-beta-002"}

    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["ok"] is True

    # Workspace A gets its own starter items
    list_a = client.get("/api/items", headers=ws_a)
    assert list_a.status_code == 200
    assert list_a.json()["summary"]["total"] == 3

    # Create a custom item in Workspace A
    create_res = client.post(
        "/api/items",
        headers=ws_a,
        json={
            "title": "Workspace A Secret Task",
            "description": "Only visible to workspace A",
            "category": "Private",
            "priority": "high",
            "status": "todo",
        },
    )
    assert create_res.status_code == 201
    secret_item = create_res.json()["item"]
    assert secret_item["workspaceId"] == "workspace-alpha-001"

    # Workspace B cannot see Workspace A's item
    list_b = client.get("/api/items", headers=ws_b)
    assert list_b.status_code == 200
    titles_b = [item["title"] for item in list_b.json()["items"]]
    assert "Workspace A Secret Task" not in titles_b

    # Workspace B cannot read, update, or delete Workspace A's item
    assert client.get(f"/api/items/{secret_item['id']}", headers=ws_b).status_code == 404
    assert (
        client.patch(
            f"/api/items/{secret_item['id']}",
            headers=ws_b,
            json={"status": "done"},
        ).status_code
        == 404
    )
    assert client.delete(f"/api/items/{secret_item['id']}", headers=ws_b).status_code == 404


def test_full_crud_lifecycle_and_validation(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    headers = {"X-Workspace-Id": "workspace-crud-001"}

    # Validation errors on blank title / bad status
    bad_create = client.post("/api/items", headers=headers, json={"title": "   "})
    assert bad_create.status_code == 422

    bad_status = client.post(
        "/api/items", headers=headers, json={"title": "Valid", "status": "unknown"}
    )
    assert bad_status.status_code == 422

    # Create
    created_res = client.post(
        "/api/items",
        headers=headers,
        json={
            "title": "Build Postgres backend",
            "description": "Add SQLAlchemy models and workspace isolation",
            "category": "Backend",
            "priority": "high",
            "status": "todo",
        },
    )
    assert created_res.status_code == 201
    created = created_res.json()["item"]
    item_id = created["id"]

    # Read single
    get_res = client.get(f"/api/items/{item_id}", headers=headers)
    assert get_res.status_code == 200
    assert get_res.json()["item"]["id"] == item_id

    # Filter & search
    search_res = client.get(
        "/api/items?search=Postgres&status=todo&priority=high", headers=headers
    )
    assert search_res.status_code == 200
    assert len(search_res.json()["items"]) == 1

    # Partial update (PATCH)
    patch_res = client.patch(
        f"/api/items/{item_id}", headers=headers, json={"status": "in-progress"}
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["item"]["status"] == "in-progress"
    assert patch_res.json()["item"]["title"] == "Build Postgres backend"

    # Full update (PUT)
    put_res = client.put(
        f"/api/items/{item_id}",
        headers=headers,
        json={
            "title": "Postgres CRUD verified",
            "description": "Updated description",
            "category": "QA",
            "priority": "medium",
            "status": "done",
        },
    )
    assert put_res.status_code == 200
    updated = put_res.json()["item"]
    assert updated["title"] == "Postgres CRUD verified"
    assert updated["status"] == "done"

    # Delete
    del_res = client.delete(f"/api/items/{item_id}", headers=headers)
    assert del_res.status_code == 200

    # Confirm 404 after delete
    missing_res = client.get(f"/api/items/{item_id}", headers=headers)
    assert missing_res.status_code == 404
