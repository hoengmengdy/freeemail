import type {
  Activity,
  Domain,
  DomainCheck,
  DomainList,
  Mailbox,
  MessageDetail,
  MessageSummary,
  OTPCode,
  Paginated,
  Settings,
  Stats,
  SystemHealth,
  User,
} from "@/types";

export class ApiError extends Error {
  status: number;
  code: string;
  details?: { field: string; message: string }[];

  constructor(status: number, code: string, message: string, details?: ApiError["details"]) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

/** Fired when the server says the session is no longer valid. */
export const AUTH_EXPIRED_EVENT = "mailbox-hub:auth-expired";

function readCookie(name: string): string | null {
  const match = document.cookie.split("; ").find((c) => c.startsWith(`${name}=`));
  return match ? decodeURIComponent(match.split("=").slice(1).join("=")) : null;
}

type Query = Record<string, string | number | boolean | undefined | null>;

function buildUrl(path: string, query?: Query): string {
  const params = new URLSearchParams();
  Object.entries(query ?? {}).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") params.set(k, String(v));
  });
  const qs = params.toString();
  return `/api${path}${qs ? `?${qs}` : ""}`;
}

async function request<T>(method: string, path: string, body?: unknown, query?: Query): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (method !== "GET") {
    const csrf = readCookie("csrf_access_token");
    if (csrf) headers["X-CSRF-TOKEN"] = csrf;
  }

  let res: Response;
  try {
    res = await fetch(buildUrl(path, query), {
      method,
      headers,
      credentials: "same-origin",
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError(0, "network_error", "Cannot reach the server. Check your connection.");
  }

  const data = res.headers.get("content-type")?.includes("application/json")
    ? await res.json().catch(() => null)
    : null;

  if (!res.ok) {
    const err = data?.error;
    if (res.status === 401 && !path.startsWith("/auth/login") && !path.startsWith("/auth/setup")) {
      window.dispatchEvent(new Event(AUTH_EXPIRED_EVENT));
    }
    throw new ApiError(
      res.status,
      err?.code ?? "error",
      err?.message ?? (res.status === 429 ? "Too many requests. Slow down." : "Request failed."),
      err?.details,
    );
  }
  return data as T;
}

const api = {
  get: <T>(path: string, query?: Query) => request<T>("GET", path, undefined, query),
  post: <T>(path: string, body?: unknown) => request<T>("POST", path, body ?? {}),
  patch: <T>(path: string, body?: unknown) => request<T>("PATCH", path, body ?? {}),
  delete: <T>(path: string, query?: Query) => request<T>("DELETE", path, undefined, query),
};

export const authApi = {
  setupStatus: () => api.get<{ setup_required: boolean; setup_enabled: boolean }>("/auth/setup-status"),
  setup: (email: string, password: string, setup_token: string) =>
    api.post<{ user: User }>("/auth/setup", { email, password, setup_token }),
  login: (email: string, password: string) => api.post<{ user: User }>("/auth/login", { email, password }),
  logout: () => api.post<{ ok: boolean }>("/auth/logout"),
  me: () => api.get<{ user: User }>("/auth/me"),
  changePassword: (current_password: string, new_password: string) =>
    api.post<{ user: User }>("/auth/change-password", { current_password, new_password }),
};

export const domainsApi = {
  list: () => api.get<DomainList>("/domains"),
  create: (domain_name: string, provider?: string) =>
    api.post<{ domain: Domain }>("/domains", { domain_name, provider }),
  verify: (id: string) => api.post<{ domain: Domain; check: DomainCheck }>(`/domains/${id}/verify`),
  remove: (id: string, force = false) => api.delete<{ ok: boolean }>(`/domains/${id}`, { force: force || undefined }),
};

export interface MailboxQuery extends Query {
  page?: number;
  per_page?: number;
  q?: string;
  status?: string;
  domain_id?: string;
  sort?: string;
}

export interface GenerateInput {
  domain_id: string;
  style?: "readable" | "random";
  ttl_hours?: number | null;
  label?: string | null;
}

export const mailboxesApi = {
  list: (query: MailboxQuery) => api.get<Paginated<Mailbox>>("/mailboxes", query),
  get: (id: string) => api.get<{ mailbox: Mailbox }>(`/mailboxes/${id}`),
  create: (input: GenerateInput & { username?: string }) => api.post<{ mailbox: Mailbox }>("/mailboxes", input),
  bulk: (input: GenerateInput & { count: number }) =>
    api.post<{ created: number; items: Mailbox[] }>("/mailboxes/bulk", input),
  update: (id: string, input: { status?: "active" | "disabled"; label?: string }) =>
    api.patch<{ mailbox: Mailbox }>(`/mailboxes/${id}`, input),
  remove: (id: string) => api.delete<{ ok: boolean }>(`/mailboxes/${id}`),
  bulkDelete: (ids: string[]) => api.post<{ deleted: number }>("/mailboxes/bulk-delete", { ids }),
  async exportCsv(query: MailboxQuery): Promise<Blob> {
    const res = await fetch(buildUrl("/mailboxes/export", query), { credentials: "same-origin" });
    if (!res.ok) throw new ApiError(res.status, "export_failed", "Export failed.");
    return res.blob();
  },
};

export interface MessageQuery extends Query {
  page?: number;
  per_page?: number;
  q?: string;
  status?: "unread" | "read" | "";
  mailbox_id?: string;
  has_otp?: boolean;
  sort?: string;
}

export const messagesApi = {
  list: (query: MessageQuery) => api.get<Paginated<MessageSummary>>("/messages", query),
  get: (id: string) => api.get<{ message: MessageDetail }>(`/messages/${id}`),
  setRead: (id: string, is_read: boolean) =>
    api.patch<{ message: MessageSummary }>(`/messages/${id}/read`, { is_read }),
  remove: (id: string) => api.delete<{ ok: boolean }>(`/messages/${id}`),
  markAllRead: () => api.post<{ updated: number }>("/messages/mark-all-read"),
};

export const otpApi = {
  list: (query: { page?: number; per_page?: number; q?: string }) => api.get<Paginated<OTPCode>>("/otp", query),
  get: (id: string) => api.get<{ otp: OTPCode }>(`/otp/${id}`),
};

export const pushApi = {
  config: () => api.get<{ enabled: boolean; public_key: string | null }>("/push/config"),
  subscribe: (endpoint: string, keys: { p256dh: string; auth: string }) =>
    api.post<{ ok: boolean }>("/push/subscribe", { endpoint, keys }),
  unsubscribe: (endpoint: string) => api.post<{ ok: boolean }>("/push/unsubscribe", { endpoint }),
  test: () => api.post<{ sent: number }>("/push/test"),
};

export const systemApi = {
  stats: () => api.get<Stats>("/stats"),
  activity: (query: { page?: number; per_page?: number } = {}) => api.get<Paginated<Activity>>("/activity", query),
  health: () => api.get<SystemHealth>("/system/health"),
  settings: () => api.get<{ settings: Settings }>("/settings"),
  updateSettings: (changes: Partial<Settings>) => api.patch<{ settings: Settings }>("/settings", changes),
};
