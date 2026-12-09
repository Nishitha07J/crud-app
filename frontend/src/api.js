const API_BASE = import.meta.env.VITE_API_URL || "";
const STORAGE_KEY = "taskflow_workspace_id";
const WORKSPACE_PATTERN = /^[a-zA-Z0-9_-]{8,64}$/;

function generateWorkspaceId() {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `ws-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

function syncUrlBoardParam(workspaceId) {
  const url = new URL(window.location.href);
  url.searchParams.set("board", workspaceId);
  window.history.replaceState({}, "", url.toString());
}

export function getOrCreateWorkspaceId() {
  const url = new URL(window.location.href);
  const boardFromUrl = url.searchParams.get("board")?.trim();
  if (boardFromUrl && WORKSPACE_PATTERN.test(boardFromUrl)) {
    localStorage.setItem(STORAGE_KEY, boardFromUrl);
    return boardFromUrl;
  }

  const stored = localStorage.getItem(STORAGE_KEY)?.trim();
  if (stored && WORKSPACE_PATTERN.test(stored)) {
    syncUrlBoardParam(stored);
    return stored;
  }

  const created = generateWorkspaceId();
  localStorage.setItem(STORAGE_KEY, created);
  syncUrlBoardParam(created);
  return created;
}

export function createNewWorkspaceId() {
  const created = generateWorkspaceId();
  localStorage.setItem(STORAGE_KEY, created);
  syncUrlBoardParam(created);
  return created;
}

async function request(path, workspaceId, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: {
      "Content-Type": "application/json",
      "X-Workspace-Id": workspaceId,
      ...(options.headers || {}),
    },
    ...options,
  });

  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = Array.isArray(payload.detail)
      ? payload.detail.map((d) => d.msg).join(", ")
      : payload.detail || payload.error;
    throw new Error(detail || `Request failed (${response.status})`);
  }
  return payload;
}

export function fetchItems(workspaceId, filters) {
  const params = new URLSearchParams({
    search: filters.search.trim(),
    status: filters.status,
    priority: filters.priority,
    sort: filters.sort,
  });
  return request(`/api/items?${params.toString()}`, workspaceId);
}

export function createItem(workspaceId, data) {
  return request("/api/items", workspaceId, {
    method: "POST",
    body: JSON.stringify(data),
  });
}

export function updateItem(workspaceId, id, data) {
  return request(`/api/items/${encodeURIComponent(id)}`, workspaceId, {
    method: "PUT",
    body: JSON.stringify(data),
  });
}

export function patchItem(workspaceId, id, data) {
  return request(`/api/items/${encodeURIComponent(id)}`, workspaceId, {
    method: "PATCH",
    body: JSON.stringify(data),
  });
}

export function deleteItem(workspaceId, id) {
  return request(`/api/items/${encodeURIComponent(id)}`, workspaceId, {
    method: "DELETE",
  });
}
