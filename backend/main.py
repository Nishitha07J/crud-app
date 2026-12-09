from __future__ import annotations

import os
import re
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Generator, Literal, Optional

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import ForeignKey, String, Text, case, create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

FRONTEND_DIST_DIR = BASE_DIR.parent / "frontend" / "dist"
DEFAULT_DATABASE_URL = "postgresql+psycopg://postgres:postgres@localhost:5432/taskflow"

StatusType = Literal["todo", "in-progress", "done"]
PriorityType = Literal["low", "medium", "high"]
SortType = Literal["newest", "oldest", "priority", "title"]

WORKSPACE_ID_PATTERN = re.compile(r"^[a-zA-Z0-9_-]{8,64}$")

SEED_ITEMS = [
    {
        "title": "Review project requirements",
        "description": "Confirm core CRUD flows, filtering, and validation rules.",
        "category": "Planning",
        "priority": "high",
        "status": "done",
    },
    {
        "title": "Connect PostgreSQL workspace storage",
        "description": "Isolate tasks by workspace ID so every user gets their own board.",
        "category": "Backend",
        "priority": "high",
        "status": "in-progress",
    },
    {
        "title": "Share or bookmark your board link",
        "description": "Use the Copy Board Link button to keep your board synced across tabs.",
        "category": "Frontend",
        "priority": "medium",
        "status": "todo",
    },
]


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def normalize_database_url(raw_url: str) -> str:
    url = raw_url.strip()
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


class Base(DeclarativeBase):
    pass


class WorkspaceModel(Base):
    __tablename__ = "workspaces"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    created_at: Mapped[str] = mapped_column(String(40), nullable=False)


class ItemModel(Base):
    __tablename__ = "items"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    category: Mapped[str] = mapped_column(String(40), nullable=False, default="General")
    priority: Mapped[str] = mapped_column(String(16), nullable=False, default="medium")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="todo")
    created_at: Mapped[str] = mapped_column(String(40), nullable=False)
    updated_at: Mapped[str] = mapped_column(String(40), nullable=False)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "workspaceId": self.workspace_id,
            "title": self.title,
            "description": self.description,
            "category": self.category,
            "priority": self.priority,
            "status": self.status,
            "createdAt": self.created_at,
            "updatedAt": self.updated_at,
        }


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
    workspaceId: str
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


def get_workspace_id(
    x_workspace_id: Optional[str] = Header(default=None, alias="X-Workspace-Id"),
) -> str:
    if not x_workspace_id or not WORKSPACE_ID_PATTERN.match(x_workspace_id.strip()):
        raise HTTPException(
            status_code=400,
            detail="Missing or invalid X-Workspace-Id header (8-64 alphanumeric, '-' or '_' chars).",
        )
    return x_workspace_id.strip()


def ensure_workspace(db: Session, workspace_id: str, seed_if_new: bool = False) -> None:
    existing = db.get(WorkspaceModel, workspace_id)
    if existing is not None:
        return

    now = utc_now_iso()
    db.add(WorkspaceModel(id=workspace_id, created_at=now))
    if seed_if_new:
        for seed in SEED_ITEMS:
            db.add(
                ItemModel(
                    id=str(uuid.uuid4()),
                    workspace_id=workspace_id,
                    title=seed["title"],
                    description=seed["description"],
                    category=seed["category"],
                    priority=seed["priority"],
                    status=seed["status"],
                    created_at=now,
                    updated_at=now,
                )
            )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()


def create_app(database_url: Optional[str] = None) -> FastAPI:
    resolved_url = normalize_database_url(
        database_url or os.getenv("DATABASE_URL") or DEFAULT_DATABASE_URL
    )
    engine_kwargs: dict = {"pool_pre_ping": True}
    if resolved_url.startswith("sqlite"):
        engine_kwargs["connect_args"] = {"check_same_thread": False}

    engine = create_engine(resolved_url, **engine_kwargs)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    schema_lock = threading.Lock()
    schema_ready = False

    def ensure_schema() -> None:
        nonlocal schema_ready
        if schema_ready:
            return
        with schema_lock:
            if not schema_ready:
                Base.metadata.create_all(bind=engine)
                schema_ready = True

    def get_db() -> Generator[Session, None, None]:
        ensure_schema()
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    allowed_origins_raw = os.getenv(
        "ALLOWED_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,http://127.0.0.1:3000",
    )
    allowed_origins = [origin.strip() for origin in allowed_origins_raw.split(",") if origin.strip()]
    render_url = os.getenv("RENDER_EXTERNAL_URL", "").strip()
    if render_url and render_url not in allowed_origins:
        allowed_origins.append(render_url)

    app = FastAPI(title="TaskFlow CRUD API (PostgreSQL)", version="3.0.0")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health")
    def health(db: Session = Depends(get_db)) -> dict:
        db.execute(select(1))
        return {"ok": True, "database": "connected", "timestamp": utc_now_iso()}

    @app.get("/api/items", response_model=ItemListResponse)
    def list_items(
        search: str = Query(default=""),
        status: str = Query(default="all"),
        priority: str = Query(default="all"),
        sort: SortType = Query(default="newest"),
        workspace_id: str = Depends(get_workspace_id),
        db: Session = Depends(get_db),
    ) -> ItemListResponse:
        ensure_workspace(db, workspace_id, seed_if_new=True)

        all_rows = db.scalars(
            select(ItemModel).where(ItemModel.workspace_id == workspace_id)
        ).all()

        summary = Summary(
            total=len(all_rows),
            todo=sum(1 for row in all_rows if row.status == "todo"),
            inProgress=sum(1 for row in all_rows if row.status == "in-progress"),
            done=sum(1 for row in all_rows if row.status == "done"),
        )

        stmt = select(ItemModel).where(ItemModel.workspace_id == workspace_id)
        if status != "all":
            stmt = stmt.where(ItemModel.status == status)
        if priority != "all":
            stmt = stmt.where(ItemModel.priority == priority)

        query = search.strip().lower()
        if sort == "oldest":
            stmt = stmt.order_by(ItemModel.created_at.asc())
        elif sort == "priority":
            priority_order = case(
                (ItemModel.priority == "high", 3),
                (ItemModel.priority == "medium", 2),
                else_=1,
            )
            stmt = stmt.order_by(priority_order.desc(), ItemModel.updated_at.desc())
        elif sort == "title":
            stmt = stmt.order_by(ItemModel.title.asc())
        else:
            stmt = stmt.order_by(ItemModel.updated_at.desc())

        rows = db.scalars(stmt).all()
        if query:
            rows = [
                row
                for row in rows
                if query in f"{row.title} {row.description} {row.category}".lower()
            ]

        return ItemListResponse(items=[row.to_dict() for row in rows], summary=summary)

    @app.post("/api/items", response_model=ItemResponse, status_code=201)
    def create_item(
        payload: ItemCreate,
        workspace_id: str = Depends(get_workspace_id),
        db: Session = Depends(get_db),
    ) -> ItemResponse:
        ensure_workspace(db, workspace_id, seed_if_new=False)
        now = utc_now_iso()
        row = ItemModel(
            id=str(uuid.uuid4()),
            workspace_id=workspace_id,
            **payload.model_dump(),
            created_at=now,
            updated_at=now,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return ItemResponse(item=row.to_dict())

    @app.get("/api/items/{item_id}", response_model=ItemResponse)
    def get_item(
        item_id: str,
        workspace_id: str = Depends(get_workspace_id),
        db: Session = Depends(get_db),
    ) -> ItemResponse:
        row = db.scalar(
            select(ItemModel).where(
                ItemModel.id == item_id,
                ItemModel.workspace_id == workspace_id,
            )
        )
        if row is None:
            raise HTTPException(status_code=404, detail="Item not found.")
        return ItemResponse(item=row.to_dict())

    @app.put("/api/items/{item_id}", response_model=ItemResponse)
    def replace_item(
        item_id: str,
        payload: ItemUpdate,
        workspace_id: str = Depends(get_workspace_id),
        db: Session = Depends(get_db),
    ) -> ItemResponse:
        row = db.scalar(
            select(ItemModel).where(
                ItemModel.id == item_id,
                ItemModel.workspace_id == workspace_id,
            )
        )
        if row is None:
            raise HTTPException(status_code=404, detail="Item not found.")

        for field, value in payload.model_dump().items():
            setattr(row, field, value)
        row.updated_at = utc_now_iso()
        db.commit()
        db.refresh(row)
        return ItemResponse(item=row.to_dict())

    @app.patch("/api/items/{item_id}", response_model=ItemResponse)
    def patch_item(
        item_id: str,
        payload: ItemPatch,
        workspace_id: str = Depends(get_workspace_id),
        db: Session = Depends(get_db),
    ) -> ItemResponse:
        row = db.scalar(
            select(ItemModel).where(
                ItemModel.id == item_id,
                ItemModel.workspace_id == workspace_id,
            )
        )
        if row is None:
            raise HTTPException(status_code=404, detail="Item not found.")

        for field, value in payload.model_dump(exclude_unset=True).items():
            setattr(row, field, value)
        row.updated_at = utc_now_iso()
        db.commit()
        db.refresh(row)
        return ItemResponse(item=row.to_dict())

    @app.delete("/api/items/{item_id}", response_model=DeleteResponse)
    def delete_item(
        item_id: str,
        workspace_id: str = Depends(get_workspace_id),
        db: Session = Depends(get_db),
    ) -> DeleteResponse:
        row = db.scalar(
            select(ItemModel).where(
                ItemModel.id == item_id,
                ItemModel.workspace_id == workspace_id,
            )
        )
        if row is None:
            raise HTTPException(status_code=404, detail="Item not found.")

        deleted_data = row.to_dict()
        db.delete(row)
        db.commit()
        return DeleteResponse(deleted=deleted_data)

    if FRONTEND_DIST_DIR.exists():
        assets_dir = FRONTEND_DIST_DIR / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

        @app.get("/", include_in_schema=False)
        def serve_spa() -> FileResponse:
            return FileResponse(FRONTEND_DIST_DIR / "index.html")

    return app


app = create_app()
