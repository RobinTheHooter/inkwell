// Thin typed client for the FastAPI backend.

export type Access = "owner" | "editor" | "viewer";
export type ShareRole = "editor" | "viewer";

export interface User {
  id: number;
  email: string;
  name: string;
  color: string;
}

export interface DocSummary {
  id: number;
  title: string;
  owner: User;
  access: Access;
  updated_at: string;
  updated_by: User | null;
  share_count: number;
  excerpt: string;
}

export interface Share {
  user: User;
  role: ShareRole;
  created_at: string;
}

export interface Doc extends DocSummary {
  content: string;
  version: number;
  created_at: string;
  source_filename: string | null;
  shares: Share[];
}

export class ApiError extends Error {
  constructor(public status: number, message: string, public data: any = null) {
    super(message);
  }
}

const TOKEN_KEY = "ajaia.token";
export const tokenStore = {
  get: () => localStorage.getItem(TOKEN_KEY),
  set: (t: string) => localStorage.setItem(TOKEN_KEY, t),
  clear: () => localStorage.removeItem(TOKEN_KEY),
};

let onUnauthorized: () => void = () => {};
export function setUnauthorizedHandler(fn: () => void) {
  onUnauthorized = fn;
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = {};
  const token = tokenStore.get();
  if (token) headers.Authorization = `Bearer ${token}`;

  let payload: BodyInit | undefined;
  if (body instanceof FormData) payload = body;
  else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }

  let res: Response;
  try {
    res = await fetch(path, { method, headers, body: payload });
  } catch {
    throw new ApiError(0, "Can't reach the server. Check your connection and try again.");
  }

  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    if (res.status === 401 && path !== "/api/auth/login") onUnauthorized();
    const detail = typeof data?.detail === "string" ? data.detail : `Request failed (${res.status})`;
    throw new ApiError(res.status, detail, data);
  }
  return data as T;
}

export const api = {
  login: (email: string, password: string) =>
    request<{ token: string; user: User }>("POST", "/api/auth/login", { email, password }),
  me: () => request<User>("GET", "/api/auth/me"),
  users: () => request<User[]>("GET", "/api/users"),

  listDocs: () => request<{ owned: DocSummary[]; shared: DocSummary[] }>("GET", "/api/documents"),
  createDoc: (title?: string) => request<Doc>("POST", "/api/documents", { title }),
  getDoc: (id: number) => request<Doc>("GET", `/api/documents/${id}`),
  updateDoc: (id: number, body: { title?: string; content?: string; base_version: number }) =>
    request<Doc>("PATCH", `/api/documents/${id}`, body),
  deleteDoc: (id: number) => request<void>("DELETE", `/api/documents/${id}`),
  importDoc: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<Doc>("POST", "/api/documents/import", form);
  },

  share: (id: number, email: string, role: ShareRole) =>
    request<Share[]>("POST", `/api/documents/${id}/shares`, { email, role }),
  unshare: (id: number, userId: number) => request<Share[]>("DELETE", `/api/documents/${id}/shares/${userId}`),
};

export function timeAgo(iso: string): string {
  const seconds = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  if (seconds < 45) return "just now";
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} hr ago`;
  return new Date(iso).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}
