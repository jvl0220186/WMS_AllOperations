let accessToken = null;
let refreshPromise = null;

export function setAccessToken(token) {
  accessToken = token;
}

export function newKey() {
  return crypto.randomUUID();
}

export function formatWhen(value) {
  if (!value) return "—";
  return new Intl.DateTimeFormat("es-MX", {
    dateStyle: "short",
    timeStyle: "short",
    timeZone: "America/Chicago",
  }).format(new Date(value));
}

export function errorMessage(error) {
  const detail = error?.detail;
  if (detail && typeof detail === "object") return detail.message || detail.code || "Error";
  if (typeof detail === "string") return detail;
  return error?.message || "No se pudo completar la operación";
}

async function readBody(response) {
  if (response.status === 204) return null;
  const text = await response.text();
  if (!text) return null;
  try {
    return JSON.parse(text);
  } catch {
    return { detail: text };
  }
}

async function refreshAccess() {
  if (!refreshPromise) {
    refreshPromise = fetch("/api/v1/auth/refresh", { method: "POST", credentials: "include" })
      .then(async (response) => {
        if (!response.ok) return false;
        const data = await response.json();
        accessToken = data.access_token;
        return true;
      })
      .catch(() => false)
      .finally(() => {
        refreshPromise = null;
      });
  }
  return refreshPromise;
}

export async function api(path, options = {}, retry = true) {
  const headers = new Headers(options.headers || {});
  if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);
  if (options.idempotencyKey) headers.set("X-Idempotency-Key", options.idempotencyKey);
  let body = options.body;
  if (body && !(body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
    body = JSON.stringify(body);
  }
  const response = await fetch(path, {
    method: options.method || "GET",
    headers,
    body,
    credentials: "include",
  });
  if (response.status === 401 && retry && !path.includes("/auth/login") && !path.includes("/auth/refresh")) {
    const ok = await refreshAccess();
    if (ok) return api(path, options, false);
  }
  const data = await readBody(response);
  if (!response.ok) {
    const error = new Error(errorMessage(data));
    error.status = response.status;
    error.detail = data?.detail;
    throw error;
  }
  return data;
}

export async function login(email, password) {
  const response = await fetch("/api/v1/auth/login", {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  const data = await readBody(response);
  if (!response.ok) {
    const error = new Error(errorMessage(data));
    error.detail = data?.detail;
    throw error;
  }
  accessToken = data.access_token;
  return data;
}

export async function logout() {
  await api("/api/v1/auth/logout", { method: "POST" }).catch(() => null);
  accessToken = null;
}

export async function restoreSession() {
  const ok = await refreshAccess();
  if (!ok) return null;
  return api("/api/v1/auth/me");
}

export async function sha256Hex(file) {
  const digest = await crypto.subtle.digest("SHA-256", await file.arrayBuffer());
  return [...new Uint8Array(digest)].map((byte) => byte.toString(16).padStart(2, "0")).join("");
}

export async function uploadEvidence(file) {
  const body = new FormData();
  body.append("file", file);
  return api("/api/v1/evidence", {
    method: "POST",
    body,
    idempotencyKey: newKey(),
    headers: { "X-File-SHA256": await sha256Hex(file) },
  });
}
