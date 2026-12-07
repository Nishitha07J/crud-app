const API_BASE = import.meta.env.VITE_API_URL || "";

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: {
      "Content-Type": "application/json",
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

export function fetchItems(filters) {
  const params = new URLSearchParams({
    search: filters.search.trim(),
    status: filters.status,
    priority: filters.priority,
    sort: filters.sort,
  });
  return request(`/api/items?${params.toString()}`);
}

export function createItem(data) {
  return request("/api/items", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

export function updateItem(id, data) {
  return request(`/api/items/${encodeURIComponent(id)}`, {
    method: "PUT",
    body: JSON.stringify(data),
  });
}

export function patchItem(id, data) {
  return request(`/api/items/${encodeURIComponent(id)}`, {
    method: "PATCH",
    body: JSON.stringify(data),
  });
}

export function deleteItem(id) {
  return request(`/api/items/${encodeURIComponent(id)}`, {
    method: "DELETE",
  });
}
