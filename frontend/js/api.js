const TOKEN_KEY = "maqadi_token";
const API_BASE = "/api/v1";

export class ApiError extends Error {
  constructor(status, code, message, existingItemId = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.existingItemId = existingItemId;
  }
}

export function getToken() {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token) {
  localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken() {
  localStorage.removeItem(TOKEN_KEY);
}

export async function apiRequest(path, options = {}) {
  const headers = new Headers(options.headers || {});
  if (options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const token = getToken();
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (response.status === 304) {
    return { notModified: true, etag: response.headers.get("ETag"), data: null };
  }

  const text = await response.text();
  const payload = text ? JSON.parse(text) : null;

  if (!response.ok) {
    const err = payload && payload.error ? payload.error : {};
    throw new ApiError(
      response.status,
      err.code || "unknown_error",
      err.message || "حدث خطأ غير متوقع",
      err.existing_item_id || null
    );
  }

  return {
    notModified: false,
    etag: response.headers.get("ETag"),
    data: payload,
  };
}

export async function createHousehold(body) {
  const res = await apiRequest("/households", {
    method: "POST",
    body: JSON.stringify(body),
  });
  return res.data;
}

export async function joinHousehold(body) {
  const res = await apiRequest("/households/join", {
    method: "POST",
    body: JSON.stringify(body),
  });
  return res.data;
}

export async function recoverSession(recoveryKey) {
  const res = await apiRequest("/households/recover", {
    method: "POST",
    body: JSON.stringify({ recovery_key: recoveryKey }),
  });
  return res.data;
}

export async function rotateRecoveryKey() {
  const res = await apiRequest("/me/recovery-key", {
    method: "POST",
  });
  return res.data;
}

export async function getMe() {
  const res = await apiRequest("/me");
  return res.data;
}

export async function rotateInviteCode() {
  const res = await apiRequest("/households/invite/rotate", {
    method: "POST",
  });
  return res.data;
}

export async function removeMember(memberId) {
  await apiRequest(`/households/members/${encodeURIComponent(memberId)}`, {
    method: "DELETE",
  });
}

export async function changeMemberRole(memberId, role) {
  const res = await apiRequest(`/households/members/${encodeURIComponent(memberId)}/role`, {
    method: "PATCH",
    body: JSON.stringify({ role }),
  });
  return res.data;
}

export async function listItems(etag = null, sort = "default") {
  const headers = {};
  if (etag) {
    headers["If-None-Match"] = etag;
  }
  const query = sort && sort !== "default" ? `?sort=${encodeURIComponent(sort)}` : "";
  return apiRequest(`/items${query}`, { headers });
}

export async function setItemStatus(itemId, status) {
  const res = await apiRequest(`/items/${encodeURIComponent(itemId)}/status`, {
    method: "POST",
    body: JSON.stringify({ status }),
  });
  return res.data;
}

export async function createItem(body) {
  const res = await apiRequest("/items", {
    method: "POST",
    body: JSON.stringify(body),
  });
  return res.data;
}

export async function updateItem(itemId, body) {
  const res = await apiRequest(`/items/${encodeURIComponent(itemId)}`, {
    method: "PATCH",
    body: JSON.stringify(body),
  });
  return res.data;
}

export async function assignItem(itemId, memberId) {
  const res = await apiRequest(`/items/${encodeURIComponent(itemId)}/assign`, {
    method: "POST",
    body: JSON.stringify({ member_id: memberId }),
  });
  return res.data;
}

export async function unassignItem(itemId) {
  const res = await apiRequest(`/items/${encodeURIComponent(itemId)}/assign`, {
    method: "DELETE",
  });
  return res.data;
}

export async function deleteItem(itemId) {
  const res = await apiRequest(`/items/${encodeURIComponent(itemId)}`, {
    method: "DELETE",
  });
  return res.data;
}

export async function restoreItem(itemId) {
  const res = await apiRequest(`/items/${encodeURIComponent(itemId)}/restore`, {
    method: "POST",
  });
  return res.data;
}

export async function getTrash() {
  const res = await apiRequest("/items/trash");
  return res.data;
}

export async function getItemEvents(limit = 100, itemId = null) {
  const params = new URLSearchParams({ limit: String(limit) });
  if (itemId) params.set("item_id", itemId);
  const res = await apiRequest(`/items/events?${params.toString()}`);
  return res.data;
}

export async function previewPaste(text) {
  const res = await apiRequest("/paste/preview", {
    method: "POST",
    body: JSON.stringify({ text }),
  });
  return res.data;
}

export async function confirmPaste(items) {
  const res = await apiRequest("/paste/confirm", {
    method: "POST",
    body: JSON.stringify({ items }),
  });
  return res.data;
}

export async function getItemHistory(limit = 50) {
  const res = await apiRequest(`/items/history?limit=${encodeURIComponent(limit)}`);
  return res.data;
}

export async function getVapidPublicKey() {
  const res = await apiRequest("/push/vapid-public-key");
  return res.data;
}

export async function subscribePush(subscription) {
  const res = await apiRequest("/push/subscribe", {
    method: "POST",
    body: JSON.stringify(subscription),
  });
  return res.data;
}

export async function unsubscribePush(endpoint) {
  const res = await apiRequest("/push/subscribe", {
    method: "DELETE",
    body: JSON.stringify({ endpoint }),
  });
  return res.data;
}

export async function sendTestPush() {
  const res = await apiRequest("/push/test", {
    method: "POST",
  });
  return res.data;
}

export async function clearBoughtItems() {
  const res = await apiRequest("/items/clear-bought", {
    method: "POST",
    body: JSON.stringify({ older_than_hours: 0 }),
  });
  return res.data;
}

export async function deleteMe() {
  await apiRequest("/me", { method: "DELETE" });
}

export async function getSuggestions(q = null) {
  const query = q !== null ? `?q=${encodeURIComponent(q)}` : "";
  const res = await apiRequest(`/items/suggestions${query}`);
  return res.data ?? [];
}

export async function listRecurring() {
  const res = await apiRequest("/recurring");
  return res.data;
}

export async function createRecurring(body) {
  const res = await apiRequest("/recurring", {
    method: "POST",
    body: JSON.stringify(body),
  });
  return res.data;
}

export async function updateRecurring(templateId, body) {
  const res = await apiRequest(`/recurring/${encodeURIComponent(templateId)}`, {
    method: "PATCH",
    body: JSON.stringify(body),
  });
  return res.data;
}

export async function deleteRecurring(templateId) {
  await apiRequest(`/recurring/${encodeURIComponent(templateId)}`, {
    method: "DELETE",
  });
}

export async function getDueRecurring() {
  const res = await apiRequest("/recurring/due");
  return res.data;
}

export async function applyRecurring(templateIds) {
  const res = await apiRequest("/recurring/apply", {
    method: "POST",
    body: JSON.stringify({ template_ids: templateIds }),
  });
  return res.data;
}
