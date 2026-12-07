from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

StatusType = Literal["todo", "in-progress", "done"]
PriorityType = Literal["low", "medium", "high"]
SortType = Literal["newest", "oldest", "priority", "title"]

PRIORITY_RANK: dict[str, int] = {"high": 3, "medium": 2, "low": 1}

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_FILE = BASE_DIR / "data" / "items.json"
FRONTEND_DIST_DIR = BASE_DIR.parent / "frontend" / "dist"

SEED_ITEMS = [
    {
        "id": "seed-1",
        "title": "Review project requirements",
        "description": "Confirm core CRUD flows, filtering, and validation rules.",
        "category": "Planning",
        "priority": "high",
        "status": "done",
        "createdAt": "2026-12-01T09:00:00.000Z",
        "updatedAt": "2026-12-01T10:30:00.000Z",
    },
    {
        "id": "seed-2",
        "title": "Build REST API endpoints",
        "description": "Implement GET, POST, PUT, PATCH, and DELETE handlers with JSON persistence.",
        "category": "Backend",
        "priority": "high",
        "status": "in-progress",
        "createdAt": "2026-12-02T11:15:00.000Z",
        "updatedAt": "2026-12-02T14:00:00.000Z",
    },
    {
        "id": "seed-3",
        "title": "Add keyboard shortcuts and accessibility checks",
        "description": "Ensure labels, focus management, and semantic landmarks work smoothly.",
        "category": "Frontend",
        "priority": "medium",
        "status": "todo",
        "createdAt": "2026-12-03T08:45:00.000Z",
        "updatedAt": "2026-12-03T08:45:00.000Z",
    },
]


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class ItemBase(BaseModel):
    title: str = Field(..., min_length=1, max_length=120)
    description: str = Field(default="", max_length=500)
    category: str = Field(default="General", max_length=40)
    priority: PriorityType = "medium"
    status: StatusType = "todo"

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Title is required and cannot be blank.")
        return cleaned

    @field_validator("description")
    @classmethod
    def clean_description(cls, value: str) -> str:
        return value.strip()

    @field_validator("category")
    @classmethod
    def clean_category(cls, value: str) -> str:
        return value.strip() or "General"


class ItemCreate(ItemBase):
    pass


class ItemUpdate(ItemBase):
    pass


class ItemPatch(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=120)
    description: Optional[str] = Field(default=None, max_length=500)
    category: Optional[str] = Field(default=None, max_length=40)
    priority: Optional[PriorityType] = None
    status: Optional[StatusType] = None

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Title cannot be blank.")
        return cleaned

    @field_validator("description")
    @classmethod
    def clean_description(cls, value: Optional[str]) -> Optional[str]:
        return value.strip() if value is not None else None

    @field_validator("category")
    @classmethod
    def clean_category(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return value.strip() or "General"


class Item(ItemBase):
    id: str
    createdAt: str
    updatedAt: str


class Summary(BaseModel):
    total: int
    todo: int
    inProgress: int
    done: int


class ItemListResponse(BaseModel):
    items: list[Item]
    summary: Summary


class ItemResponse(BaseModel):
    item: Item


class DeleteResponse(BaseModel):
    deleted: Item


class ItemStore:
    """Simple JSON-file backed store with atomic writes."""

    def __init__(self, data_file: Path) -> None:
        self.data_file = data_file
        self._ensure_initialized()

    def _ensure_initialized(self) -> None:
        self.data_file.parent.mkdir(parents=True, exist_ok=True)
        if not self.data_file.exists():
            self.save(SEED_ITEMS)

    def load(self) -> list[dict]:
        self._ensure_initialized()
        raw = self.data_file.read_text(encoding="utf-8").strip()
        if not raw:
            return []
        return json.loads(raw)

    def save(self, items: list[dict]) -> None:
        self.data_file.parent.mkdir(parents=True, exist_ok=True)
        temp_file = self.data_file.with_suffix(f".{os.getpid()}.tmp")
        temp_file.write_text(json.dumps(items, indent=2), encoding="utf-8")
        temp_file.replace(self.data_file)


def filter_and_sort_items(
    items: list[dict],
    search: str,
    status: str,
    priority: str,
    sort: SortType,
) -> list[dict]:
    query = search.strip().lower()
    filtered = []
    for item in items:
        if status != "all" and item.get("status") != status:
            continue
        if priority != "all" and item.get("priority") != priority:
            continue
        if query:
            haystack = " ".join(
                [
                    item.get("title", ""),
                    item.get("description", ""),
                    item.get("category", ""),
                ]
            ).lower()
            if query not in haystack:
                continue
        filtered.append(item)

    if sort == "oldest":
        return sorted(filtered, key=lambda i: i.get("createdAt", ""))
    if sort == "priority":
        return sorted(filtered, key=lambda i: PRIORITY_RANK.get(i.get("priority", ""), 0), reverse=True)
    if sort == "title":
        return sorted(filtered, key=lambda i: i.get("title", "").lower())
    return sorted(filtered, key=lambda i: i.get("updatedAt", ""), reverse=True)


def create_app(data_file: Path | str | None = None) -> FastAPI:
    resolved_data_file = Path(data_file) if data_file else DEFAULT_DATA_FILE
    store = ItemStore(resolved_data_file)

    app = FastAPI(title="TaskFlow CRUD API", version="2.0.0")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health")
    def health() -> dict:
        return {"ok": True, "timestamp": utc_now_iso()}

    @app.get("/api/items", response_model=ItemListResponse)
    def list_items(
        search: str = Query(default=""),
        status: str = Query(default="all"),
        priority: str = Query(default="all"),
        sort: SortType = Query(default="newest"),
    ) -> ItemListResponse:
        items = store.load()
        result = filter_and_sort_items(items, search, status, priority, sort)
        summary = Summary(
            total=len(items),
            todo=sum(1 for i in items if i.get("status") == "todo"),
            inProgress=sum(1 for i in items if i.get("status") == "in-progress"),
            done=sum(1 for i in items if i.get("status") == "done"),
        )
        return ItemListResponse(items=result, summary=summary)

    @app.post("/api/items", response_model=ItemResponse, status_code=201)
    def create_item(payload: ItemCreate) -> ItemResponse:
        now = utc_now_iso()
        new_item = {
            "id": str(uuid.uuid4()),
            **payload.model_dump(),
            "createdAt": now,
            "updatedAt": now,
        }
        items = store.load()
        items.insert(0, new_item)
        store.save(items)
        return ItemResponse(item=new_item)

    @app.get("/api/items/{item_id}", response_model=ItemResponse)
    def get_item(item_id: str) -> ItemResponse:
        items = store.load()
        for item in items:
            if item.get("id") == item_id:
                return ItemResponse(item=item)
        raise HTTPException(status_code=404, detail="Item not found.")

    @app.put("/api/items/{item_id}", response_model=ItemResponse)
    def replace_item(item_id: str, payload: ItemUpdate) -> ItemResponse:
        items = store.load()
        for idx, item in enumerate(items):
            if item.get("id") == item_id:
                updated = {
                    **item,
                    **payload.model_dump(),
                    "updatedAt": utc_now_iso(),
                }
                items[idx] = updated
                store.save(items)
                return ItemResponse(item=updated)
        raise HTTPException(status_code=404, detail="Item not found.")

    @app.patch("/api/items/{item_id}", response_model=ItemResponse)
    def patch_item(item_id: str, payload: ItemPatch) -> ItemResponse:
        items = store.load()
        updates = payload.model_dump(exclude_unset=True)
        for idx, item in enumerate(items):
            if item.get("id") == item_id:
                updated = {
                    **item,
                    **updates,
                    "updatedAt": utc_now_iso(),
                }
                items[idx] = updated
                store.save(items)
                return ItemResponse(item=updated)
        raise HTTPException(status_code=404, detail="Item not found.")

    @app.delete("/api/items/{item_id}", response_model=DeleteResponse)
    def delete_item(item_id: str) -> DeleteResponse:
        items = store.load()
        for idx, item in enumerate(items):
            if item.get("id") == item_id:
                deleted = items.pop(idx)
                store.save(items)
                return DeleteResponse(deleted=deleted)
        raise HTTPException(status_code=404, detail="Item not found.")

    if FRONTEND_DIST_DIR.exists():
        assets_dir = FRONTEND_DIST_DIR / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

        @app.get("/", include_in_schema=False)
        def serve_spa() -> FileResponse:
            return FileResponse(FRONTEND_DIST_DIR / "index.html")

    return app


app = create_app()
