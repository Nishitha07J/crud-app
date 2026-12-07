from pathlib import Path

from fastapi.testclient import TestClient

from main import create_app


def make_client(tmp_path: Path) -> TestClient:
    data_file = tmp_path / "items.json"
    app = create_app(data_file=data_file)
    return TestClient(app)


def test_health_and_seed_items(tmp_path: Path) -> None:
    client = make_client(tmp_path)

    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["ok"] is True

    listing = client.get("/api/items")
    assert listing.status_code == 200
    body = listing.json()
    assert body["summary"]["total"] == 3
    assert len(body["items"]) == 3


def test_full_crud_lifecycle_and_validation(tmp_path: Path) -> None:
    client = make_client(tmp_path)

    # Validation errors on blank title / bad status
    bad_create = client.post("/api/items", json={"title": "   "})
    assert bad_create.status_code == 422

    bad_status = client.post("/api/items", json={"title": "Valid", "status": "unknown"})
    assert bad_status.status_code == 422

    # Create
    created_res = client.post(
        "/api/items",
        json={
            "title": "Build FastAPI backend",
            "description": "Add Pydantic validation and CRUD routes",
            "category": "Backend",
            "priority": "high",
            "status": "todo",
        },
    )
    assert created_res.status_code == 201
    created = created_res.json()["item"]
    item_id = created["id"]
    assert created["title"] == "Build FastAPI backend"

    # Read single
    get_res = client.get(f"/api/items/{item_id}")
    assert get_res.status_code == 200
    assert get_res.json()["item"]["id"] == item_id

    # Filter & search
    search_res = client.get("/api/items?search=FastAPI&status=todo&priority=high")
    assert search_res.status_code == 200
    assert len(search_res.json()["items"]) == 1

    # Partial update (PATCH)
    patch_res = client.patch(f"/api/items/{item_id}", json={"status": "in-progress"})
    assert patch_res.status_code == 200
    assert patch_res.json()["item"]["status"] == "in-progress"
    assert patch_res.json()["item"]["title"] == "Build FastAPI backend"

    # Full update (PUT)
    put_res = client.put(
        f"/api/items/{item_id}",
        json={
            "title": "FastAPI CRUD verified",
            "description": "Updated description",
            "category": "QA",
            "priority": "medium",
            "status": "done",
        },
    )
    assert put_res.status_code == 200
    updated = put_res.json()["item"]
    assert updated["title"] == "FastAPI CRUD verified"
    assert updated["status"] == "done"

    # Delete
    del_res = client.delete(f"/api/items/{item_id}")
    assert del_res.status_code == 200

    # Confirm 404 after delete
    missing_res = client.get(f"/api/items/{item_id}")
    assert missing_res.status_code == 404
