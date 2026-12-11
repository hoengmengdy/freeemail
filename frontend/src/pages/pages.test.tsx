import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { AppRoutes } from "@/App";
import { mockFetch, owner, renderWithProviders } from "@/test/utils";
import type { Mailbox, OTPCode, Stats } from "@/types";

vi.mock("socket.io-client", () => ({
  io: () => ({ on: vi.fn(), removeAllListeners: vi.fn(), disconnect: vi.fn() }),
}));

const future = new Date(Date.now() + 9 * 60_000).toISOString();
const stats: Stats = {
  total_mailboxes: 1000, active_mailboxes: 998, received_messages: 42, detected_otp: 7, expired_messages: 35,
  live_messages: 7, unread_messages: 3, live_otp: 2, usage_chart: [],
};
const mailbox: Mailbox = {
  id: "mb1", email_address: "swift.falcon1234@owned.dev", domain_id: "d1", status: "active", label: null,
  received_count: 4, last_received_at: null, created_at: "2026-12-01T00:00:00Z", expires_at: null, message_count: 1,
};
const otp: OTPCode = {
  id: "o1", message_id: "msg1", code: "482913", confidence: 90, detected_at: new Date().toISOString(),
  sender: "noreply@service.io", sender_name: "Service", subject: "Your verification code",
  recipient: mailbox.email_address, mailbox_id: "mb1", expires_at: future,
};
/** userEvent with a clipboard stub, in a secure context so the async Clipboard API is used. */
function secureUser() {
  Object.defineProperty(window, "isSecureContext", { value: true, configurable: true });
  return userEvent.setup();
}

const page = <T,>(items: T[]) => ({ items, pagination: { page: 1, per_page: 25, total: items.length, pages: 1 } });

function api() {
  return mockFetch((url, init) => {
    const p = url.pathname;
    if (p === "/api/auth/me") return { body: { user: owner } };
    if (p === "/api/stats") return { body: stats };
    if (p === "/api/activity") return { body: page([]) };
    if (p === "/api/messages") return { body: page([]) };
    if (p === "/api/otp") return { body: page([otp]) };
    if (p === "/api/domains") return { body: { items: [{ id: "d1", domain_name: "owned.dev", status: "verified", provider: "mailgun" }], allow_unverified: false, expected_mx: {} } };
    if (p === "/api/mailboxes" && (!init.method || init.method === "GET")) return { body: page([mailbox]) };
    if (p === "/api/mailboxes/bulk" && init.method === "POST") {
      const { count } = JSON.parse(String(init.body));
      const items = Array.from({ length: count }, (_, i) => ({ ...mailbox, id: `n${i}`, email_address: `gen${i}@owned.dev` }));
      return { status: 201, body: { created: count, items } };
    }
    if (p === "/api/mailboxes/mb1" && init.method === "DELETE") return { body: { ok: true } };
  });
}

describe("protected pages", () => {
  it("redirects to login when signed out", async () => {
    mockFetch((url) => {
      if (url.pathname === "/api/auth/me") return { status: 401, body: { error: { code: "unauthorized", message: "x" } } };
      if (url.pathname === "/api/auth/setup-status") return { body: { setup_required: false, setup_enabled: true } };
    });
    renderWithProviders(<AppRoutes />, { route: "/mailboxes" });
    expect(await screen.findByText("Welcome back")).toBeInTheDocument();
  });

  it("dashboard shows statistics", async () => {
    api();
    renderWithProviders(<AppRoutes />, { route: "/" });
    expect(await screen.findByText("1,000", {}, { timeout: 8000 })).toBeInTheDocument();
    expect(screen.getByText("Expired messages")).toBeInTheDocument();
    expect(screen.getByText("35")).toBeInTheDocument();
    expect(screen.getAllByText("Detected OTP").length).toBeGreaterThan(0);
  });

  it("generator creates 50 addresses via the bulk endpoint", async () => {
    const calls = api();
    renderWithProviders(<AppRoutes />, { route: "/generator" });
    await userEvent.click(await screen.findByRole("button", { name: "50" }));
    await userEvent.click(screen.getByRole("button", { name: /generate 50 addresses/i }));
    expect(await screen.findByText("50 new address(es)")).toBeInTheDocument();
    const bulk = calls.find((c) => c.url.pathname === "/api/mailboxes/bulk")!;
    expect(JSON.parse(String(bulk.init.body))).toMatchObject({ domain_id: "d1", count: 50 });
  });

  it("mailbox manager lists, copies and deletes", async () => {
    const calls = api();
    const user = secureUser();
    renderWithProviders(<AppRoutes />, { route: "/mailboxes" });
    const rows = await screen.findAllByText(mailbox.email_address);
    expect(rows.length).toBeGreaterThan(0);
    const table = screen.getByRole("table");
    await user.click(within(table).getByRole("button", { name: `Copy ${mailbox.email_address}` }));
    expect(await navigator.clipboard.readText()).toBe(mailbox.email_address);
    await user.click(within(table).getByRole("button", { name: "Delete" }));
    await user.click(await screen.findByRole("button", { name: "Delete" }));
    await waitFor(() => expect(calls.some((c) => c.url.pathname === "/api/mailboxes/mb1" && c.init.method === "DELETE")).toBe(true));
  });

  it("OTP center shows code with copy and link to email", async () => {
    api();
    const user = secureUser();
    renderWithProviders(<AppRoutes />, { route: "/otp" });
    const btn = await screen.findByRole("button", { name: "Copy code 482913" });
    await user.click(btn);
    expect(await navigator.clipboard.readText()).toBe("482913");
    expect(screen.getByRole("link", { name: /open email/i })).toHaveAttribute("href", "/inbox/msg1");
    expect(screen.getByText("Your verification code")).toBeInTheDocument();
  });
});
