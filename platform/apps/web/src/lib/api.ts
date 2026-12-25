// In-memory JWT access token store — NEVER persisted to localStorage (XSS-safe!)
const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/v1";

let accessToken: string | null = null;
let sessionInfo: { user?: any; org?: any; workspace?: any; role?: string } = {};

export function setAuthSession(token: string, info: { user?: any; org?: any; workspace?: any; role?: string }) {
  accessToken = token;
  sessionInfo = info;
}

export function clearAuthSession() {
  accessToken = null;
  sessionInfo = {};
}

export function getAuthSession() {
  return { token: accessToken, ...sessionInfo };
}

export async function apiFetch<T = any>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers || {});
  if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);
  if (!(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  let res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers,
    credentials: "include",
  });

  // Attempt silent refresh via HttpOnly rotating cookie on 401
  if (res.status === 401 && path !== "/auth/login" && path !== "/auth/refresh") {
    const ref = await fetch(`${API_BASE}/auth/refresh`, { method: "POST", credentials: "include" });
    if (ref.ok) {
      const data = await ref.json();
      setAuthSession(data.access_token, data);
      headers.set("Authorization", `Bearer ${data.access_token}`);
      res = await fetch(`${API_BASE}${path}`, { ...init, headers, credentials: "include" });
    }
  }

  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || "Request failed");
  }
  return res.json();
}
