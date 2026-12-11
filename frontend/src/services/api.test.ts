import { describe, expect, it, vi } from "vitest";
import { mockFetch } from "@/test/utils";
import { ApiError, AUTH_EXPIRED_EVENT, mailboxesApi, messagesApi } from "./api";

describe("api client", () => {
  it("sends the CSRF double-submit header on mutations only", async () => {
    document.cookie = "csrf_access_token=abc123; path=/";
    const calls = mockFetch(() => ({ body: { ok: true, items: [], pagination: {} } }));
    await mailboxesApi.remove("m1");
    await messagesApi.list({ q: "hello", status: "" });
    const del = calls[0].init.headers as Record<string, string>;
    const get = calls[1].init.headers as Record<string, string>;
    expect(del["X-CSRF-TOKEN"]).toBe("abc123");
    expect(get["X-CSRF-TOKEN"]).toBeUndefined();
    expect(calls[1].url.searchParams.get("q")).toBe("hello");
    expect(calls[1].url.searchParams.has("status")).toBe(false); // empty params dropped
  });

  it("raises ApiError with server message and signals expired sessions", async () => {
    mockFetch(() => ({ status: 401, body: { error: { code: "unauthorized", message: "Session expired." } } }));
    const listener = vi.fn();
    window.addEventListener(AUTH_EXPIRED_EVENT, listener);
    await expect(messagesApi.list({})).rejects.toMatchObject({ status: 401, message: "Session expired." });
    expect(listener).toHaveBeenCalledOnce();
    window.removeEventListener(AUTH_EXPIRED_EVENT, listener);
  });

  it("maps network failure to a readable error", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed")));
    const err = await messagesApi.list({}).catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err.code).toBe("network_error");
  });
});
