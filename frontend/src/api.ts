async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(path, {
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      ...(init.headers || {}),
    },
    ...init,
  });
  if (!response.ok) {
    let detail = response.statusText;
    try {
      const body = await response.json();
      detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      detail = await response.text();
    }
    throw new Error(detail || `HTTP ${response.status}`);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  const type = response.headers.get("content-type") || "";
  if (type.includes("application/json")) {
    return (await response.json()) as T;
  }
  return (await response.text()) as T;
}

export const api = {
  me: () => request<{ id: string; email: string; display_name: string }>("/api/auth/me"),
  register: (email: string, password: string, display_name: string) =>
    request("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({ email, password, display_name }),
    }),
  login: (email: string, password: string) =>
    request("/api/auth/login", { method: "POST", body: JSON.stringify({ email, password }) }),
  logout: () => request("/api/auth/logout", { method: "POST" }),
  settings: () => request<import("./types").Settings>("/api/settings"),
  saveSettings: (payload: Record<string, unknown>) =>
    request<import("./types").Settings>("/api/settings", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  testSettings: () => request("/api/settings/test", { method: "POST" }),
  clearKey: () => request<import("./types").Settings>("/api/settings/clear-key", { method: "POST" }),
  runs: (params = "") => request<{ runs: import("./types").RunSummary[] }>(`/api/runs${params}`),
  createRun: (payload: Record<string, unknown>) =>
    request<{ id: string }>("/api/runs", { method: "POST", body: JSON.stringify(payload) }),
  run: (id: string) => request<import("./types").Workspace>(`/api/runs/${id}`),
  rename: (id: string, title: string) =>
    request(`/api/runs/${id}`, { method: "PATCH", body: JSON.stringify({ title }) }),
  pin: (id: string, pinned: boolean) =>
    request(`/api/runs/${id}/pin`, { method: "POST", body: JSON.stringify({ pinned }) }),
  remove: (id: string) => request(`/api/runs/${id}`, { method: "DELETE" }),
  papers: (id: string, params = "") =>
    request<{ papers: import("./types").Paper[] }>(`/api/runs/${id}/papers${params}`),
};
