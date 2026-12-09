import { useCallback, useEffect, useState } from "react";
import {
  createItem,
  createNewWorkspaceId,
  deleteItem,
  fetchItems,
  getOrCreateWorkspaceId,
  patchItem,
  updateItem,
} from "./api.js";

const STATUS_LABELS = {
  todo: "To Do",
  "in-progress": "In Progress",
  done: "Done",
};

const NEXT_STATUS = {
  todo: "in-progress",
  "in-progress": "done",
  done: "todo",
};

const PRIORITY_LABELS = {
  low: "Low",
  medium: "Medium",
  high: "High",
};

const INITIAL_FORM = {
  title: "",
  description: "",
  category: "",
  priority: "medium",
  status: "todo",
};

const INITIAL_FILTERS = {
  search: "",
  status: "all",
  priority: "all",
  sort: "newest",
};

function formatDate(isoString) {
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export default function App() {
  const [workspaceId, setWorkspaceId] = useState(() => getOrCreateWorkspaceId());
  const [items, setItems] = useState([]);
  const [summary, setSummary] = useState({ total: 0, todo: 0, inProgress: 0, done: 0 });
  const [loading, setLoading] = useState(true);

  const [filters, setFilters] = useState(INITIAL_FILTERS);
  const [debouncedSearch, setDebouncedSearch] = useState("");

  const [createForm, setCreateForm] = useState(INITIAL_FORM);
  const [createError, setCreateError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const [editingItem, setEditingItem] = useState(null);
  const [editError, setEditError] = useState("");
  const [savingEdit, setSavingEdit] = useState(false);

  const [deletingItem, setDeletingItem] = useState(null);
  const [toast, setToast] = useState("");

  useEffect(() => {
    const timer = setTimeout(() => setDebouncedSearch(filters.search), 180);
    return () => clearTimeout(timer);
  }, [filters.search]);

  const showToast = useCallback((message) => {
    setToast(message);
  }, []);

  useEffect(() => {
    if (!toast) return undefined;
    const timer = setTimeout(() => setToast(""), 2600);
    return () => clearTimeout(timer);
  }, [toast]);

  const loadItems = useCallback(async () => {
    setLoading(true);
    try {
      const data = await fetchItems(workspaceId, {
        ...filters,
        search: debouncedSearch,
      });
      setItems(data.items || []);
      setSummary(data.summary || { total: 0, todo: 0, inProgress: 0, done: 0 });
    } catch (err) {
      showToast(err.message);
    } finally {
      setLoading(false);
    }
  }, [debouncedSearch, filters.priority, filters.sort, filters.status, showToast, workspaceId]);

  useEffect(() => {
    loadItems();
  }, [loadItems]);

  async function handleCopyBoardLink() {
    try {
      await navigator.clipboard.writeText(window.location.href);
      showToast("Board link copied");
    } catch {
      showToast("Copy the URL from your address bar to share this board");
    }
  }

  function handleNewBoard() {
    const nextId = createNewWorkspaceId();
    setFilters(INITIAL_FILTERS);
    setWorkspaceId(nextId);
    showToast("Created a fresh private board");
  }

  async function handleCreateSubmit(event) {
    event.preventDefault();
    setCreateError("");

    const title = createForm.title.trim();
    if (!title) {
      setCreateError("Please enter a title.");
      return;
    }

    setSubmitting(true);
    try {
      await createItem(workspaceId, {
        title,
        description: createForm.description.trim(),
        category: createForm.category.trim() || "General",
        priority: createForm.priority,
        status: createForm.status,
      });
      setCreateForm(INITIAL_FORM);
      showToast("Item created");
      await loadItems();
    } catch (err) {
      setCreateError(err.message);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleQuickStatus(item) {
    const nextStatus = NEXT_STATUS[item.status] || "todo";
    try {
      await patchItem(workspaceId, item.id, { status: nextStatus });
      showToast(`Moved to ${STATUS_LABELS[nextStatus]}`);
      await loadItems();
    } catch (err) {
      showToast(err.message);
    }
  }

  async function handleEditSubmit(event) {
    event.preventDefault();
    if (!editingItem) return;
    setEditError("");

    const title = editingItem.title.trim();
    if (!title) {
      setEditError("Title cannot be empty.");
      return;
    }

    setSavingEdit(true);
    try {
      await updateItem(workspaceId, editingItem.id, {
        title,
        description: editingItem.description.trim(),
        category: editingItem.category.trim() || "General",
        priority: editingItem.priority,
        status: editingItem.status,
      });
      setEditingItem(null);
      showToast("Item updated");
      await loadItems();
    } catch (err) {
      setEditError(err.message);
    } finally {
      setSavingEdit(false);
    }
  }

  async function handleConfirmDelete() {
    if (!deletingItem) return;
    try {
      await deleteItem(workspaceId, deletingItem.id);
      setDeletingItem(null);
      showToast("Item deleted");
      await loadItems();
    } catch (err) {
      showToast(err.message);
    }
  }

  return (
    <>
      <header className="app-header">
        <div className="container header-inner">
          <div>
            <h1>TaskFlow</h1>
            <p className="subtitle">FastAPI + React + PostgreSQL CRUD</p>
            <div className="workspace-bar">
              <span className="workspace-pill" title={workspaceId}>
                Board: <code>{workspaceId.slice(0, 8)}</code>
              </span>
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={handleCopyBoardLink}
              >
                Copy Board Link
              </button>
              <button type="button" className="btn btn-ghost btn-sm" onClick={handleNewBoard}>
                New Board
              </button>
            </div>
          </div>
          <div className="stats-grid" aria-label="Task summary">
            <div className="stat-card">
              <span className="stat-label">Total</span>
              <strong className="stat-value">{summary.total}</strong>
            </div>
            <div className="stat-card">
              <span className="stat-label">To Do</span>
              <strong className="stat-value">{summary.todo}</strong>
            </div>
            <div className="stat-card">
              <span className="stat-label">In Progress</span>
              <strong className="stat-value">{summary.inProgress}</strong>
            </div>
            <div className="stat-card">
              <span className="stat-label">Done</span>
              <strong className="stat-value">{summary.done}</strong>
            </div>
          </div>
        </div>
      </header>

      <main className="container main-layout">
        <section className="panel create-panel" aria-labelledby="create-heading">
          <h2 id="create-heading">Create Item</h2>
          <form onSubmit={handleCreateSubmit} noValidate>
            <div className="field">
              <label htmlFor="create-title">
                Title <span aria-hidden="true">*</span>
              </label>
              <input
                id="create-title"
                type="text"
                maxLength={120}
                required
                placeholder="e.g., Ship FastAPI endpoints"
                value={createForm.title}
                onChange={(e) => setCreateForm({ ...createForm, title: e.target.value })}
              />
            </div>

            <div className="field">
              <label htmlFor="create-description">Description</label>
              <textarea
                id="create-description"
                rows={3}
                maxLength={500}
                placeholder="Optional notes or acceptance criteria..."
                value={createForm.description}
                onChange={(e) => setCreateForm({ ...createForm, description: e.target.value })}
              />
            </div>

            <div className="field-row">
              <div className="field">
                <label htmlFor="create-category">Category</label>
                <input
                  id="create-category"
                  type="text"
                  maxLength={40}
                  placeholder="General"
                  value={createForm.category}
                  onChange={(e) => setCreateForm({ ...createForm, category: e.target.value })}
                />
              </div>

              <div className="field">
                <label htmlFor="create-priority">Priority</label>
                <select
                  id="create-priority"
                  value={createForm.priority}
                  onChange={(e) => setCreateForm({ ...createForm, priority: e.target.value })}
                >
                  <option value="low">Low</option>
                  <option value="medium">Medium</option>
                  <option value="high">High</option>
                </select>
              </div>
            </div>

            <div className="field">
              <label htmlFor="create-status">Status</label>
              <select
                id="create-status"
                value={createForm.status}
                onChange={(e) => setCreateForm({ ...createForm, status: e.target.value })}
              >
                <option value="todo">To Do</option>
                <option value="in-progress">In Progress</option>
                <option value="done">Done</option>
              </select>
            </div>

            {createError && (
              <p className="form-error" role="alert">
                {createError}
              </p>
            )}

            <div className="form-actions">
              <button type="submit" className="btn btn-primary" disabled={submitting}>
                {submitting ? "Adding..." : "Add Item"}
              </button>
              <button
                type="button"
                className="btn btn-ghost"
                onClick={() => {
                  setCreateForm(INITIAL_FORM);
                  setCreateError("");
                }}
              >
                Reset
              </button>
            </div>
          </form>
        </section>

        <section className="panel list-panel" aria-labelledby="list-heading">
          <div className="list-header">
            <h2 id="list-heading">Items</h2>
            <button type="button" className="btn btn-ghost btn-sm" onClick={loadItems}>
              Refresh
            </button>
          </div>

          <div className="toolbar" role="search" aria-label="Filter and sort items">
            <div className="field">
              <label htmlFor="search-input" className="sr-only">
                Search items
              </label>
              <input
                id="search-input"
                type="search"
                placeholder="Search title, description, category..."
                value={filters.search}
                onChange={(e) => setFilters({ ...filters, search: e.target.value })}
              />
            </div>

            <div className="field">
              <label htmlFor="filter-status" className="sr-only">
                Filter by status
              </label>
              <select
                id="filter-status"
                value={filters.status}
                onChange={(e) => setFilters({ ...filters, status: e.target.value })}
              >
                <option value="all">All statuses</option>
                <option value="todo">To Do</option>
                <option value="in-progress">In Progress</option>
                <option value="done">Done</option>
              </select>
            </div>

            <div className="field">
              <label htmlFor="filter-priority" className="sr-only">
                Filter by priority
              </label>
              <select
                id="filter-priority"
                value={filters.priority}
                onChange={(e) => setFilters({ ...filters, priority: e.target.value })}
              >
                <option value="all">All priorities</option>
                <option value="high">High</option>
                <option value="medium">Medium</option>
                <option value="low">Low</option>
              </select>
            </div>

            <div className="field">
              <label htmlFor="sort-select" className="sr-only">
                Sort items
              </label>
              <select
                id="sort-select"
                value={filters.sort}
                onChange={(e) => setFilters({ ...filters, sort: e.target.value })}
              >
                <option value="newest">Recently updated</option>
                <option value="oldest">Oldest created</option>
                <option value="priority">Highest priority</option>
                <option value="title">Title (A–Z)</option>
              </select>
            </div>
          </div>

          {loading ? (
            <div className="empty-state">Loading items...</div>
          ) : items.length === 0 ? (
            <div className="empty-state">
              <p>No items match your current filters.</p>
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={() => setFilters(INITIAL_FILTERS)}
              >
                Clear filters
              </button>
            </div>
          ) : (
            <div className="items-list" aria-live="polite">
              {items.map((item) => {
                const nextStatus = NEXT_STATUS[item.status] || "todo";
                return (
                  <article
                    key={item.id}
                    className={`item-card${item.status === "done" ? " is-done" : ""}`}
                  >
                    <div className="item-top">
                      <h3 className="item-title">{item.title}</h3>
                      <div className="badges">
                        <span className="badge badge-category">{item.category || "General"}</span>
                        <span className={`badge badge-priority-${item.priority}`}>
                          {PRIORITY_LABELS[item.priority] || item.priority}
                        </span>
                        <span className={`badge badge-status-${item.status}`}>
                          {STATUS_LABELS[item.status] || item.status}
                        </span>
                      </div>
                    </div>

                    {item.description && <p className="item-description">{item.description}</p>}

                    <div className="item-footer">
                      <span className="item-meta">Updated {formatDate(item.updatedAt)}</span>
                      <div className="item-actions">
                        <button
                          type="button"
                          className="btn btn-ghost btn-sm"
                          onClick={() => handleQuickStatus(item)}
                        >
                          Mark {STATUS_LABELS[nextStatus]}
                        </button>
                        <button
                          type="button"
                          className="btn btn-ghost btn-sm"
                          onClick={() => {
                            setEditError("");
                            setEditingItem({ ...item });
                          }}
                        >
                          Edit
                        </button>
                        <button
                          type="button"
                          className="btn btn-danger btn-sm"
                          onClick={() => setDeletingItem(item)}
                        >
                          Delete
                        </button>
                      </div>
                    </div>
                  </article>
                );
              })}
            </div>
          )}
        </section>
      </main>

      {editingItem && (
        <div
          className="modal-backdrop"
          role="dialog"
          aria-modal="true"
          aria-labelledby="edit-dialog-title"
          onKeyDown={(e) => {
            if (e.key === "Escape") setEditingItem(null);
          }}
        >
          <div className="modal">
            <form onSubmit={handleEditSubmit} noValidate>
              <div className="modal-header">
                <h2 id="edit-dialog-title">Edit Item</h2>
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  onClick={() => setEditingItem(null)}
                >
                  Close
                </button>
              </div>

              <div className="field">
                <label htmlFor="edit-title">
                  Title <span aria-hidden="true">*</span>
                </label>
                <input
                  id="edit-title"
                  type="text"
                  maxLength={120}
                  required
                  autoFocus
                  value={editingItem.title}
                  onChange={(e) => setEditingItem({ ...editingItem, title: e.target.value })}
                />
              </div>

              <div className="field">
                <label htmlFor="edit-description">Description</label>
                <textarea
                  id="edit-description"
                  rows={3}
                  maxLength={500}
                  value={editingItem.description || ""}
                  onChange={(e) => setEditingItem({ ...editingItem, description: e.target.value })}
                />
              </div>

              <div className="field-row">
                <div className="field">
                  <label htmlFor="edit-category">Category</label>
                  <input
                    id="edit-category"
                    type="text"
                    maxLength={40}
                    value={editingItem.category || ""}
                    onChange={(e) => setEditingItem({ ...editingItem, category: e.target.value })}
                  />
                </div>

                <div className="field">
                  <label htmlFor="edit-priority">Priority</label>
                  <select
                    id="edit-priority"
                    value={editingItem.priority}
                    onChange={(e) => setEditingItem({ ...editingItem, priority: e.target.value })}
                  >
                    <option value="low">Low</option>
                    <option value="medium">Medium</option>
                    <option value="high">High</option>
                  </select>
                </div>
              </div>

              <div className="field">
                <label htmlFor="edit-status">Status</label>
                <select
                  id="edit-status"
                  value={editingItem.status}
                  onChange={(e) => setEditingItem({ ...editingItem, status: e.target.value })}
                >
                  <option value="todo">To Do</option>
                  <option value="in-progress">In Progress</option>
                  <option value="done">Done</option>
                </select>
              </div>

              {editError && (
                <p className="form-error" role="alert">
                  {editError}
                </p>
              )}

              <div className="modal-actions">
                <button
                  type="button"
                  className="btn btn-ghost"
                  onClick={() => setEditingItem(null)}
                >
                  Cancel
                </button>
                <button type="submit" className="btn btn-primary" disabled={savingEdit}>
                  {savingEdit ? "Saving..." : "Save Changes"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {deletingItem && (
        <div
          className="modal-backdrop"
          role="dialog"
          aria-modal="true"
          aria-labelledby="delete-dialog-title"
          onKeyDown={(e) => {
            if (e.key === "Escape") setDeletingItem(null);
          }}
        >
          <div className="modal modal-sm">
            <div className="modal-header">
              <h2 id="delete-dialog-title">Delete Item</h2>
            </div>
            <p className="modal-body-text">
              Are you sure you want to delete &ldquo;{deletingItem.title}&rdquo;? This action cannot
              be undone.
            </p>
            <div className="modal-actions">
              <button
                type="button"
                className="btn btn-ghost"
                onClick={() => setDeletingItem(null)}
              >
                Cancel
              </button>
              <button type="button" className="btn btn-danger" onClick={handleConfirmDelete}>
                Delete
              </button>
            </div>
          </div>
        </div>
      )}

      {toast && (
        <div className="toast" role="status" aria-live="polite">
          {toast}
        </div>
      )}
    </>
  );
}
