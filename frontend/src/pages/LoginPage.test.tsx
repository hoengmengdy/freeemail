import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { mockFetch, owner, renderWithProviders } from "@/test/utils";
import { LoginPage } from "./LoginPage";

function setup(setupRequired: boolean, loginOk = true) {
  return mockFetch((url, init) => {
    if (url.pathname === "/api/auth/me") return { status: 401, body: { error: { code: "unauthorized", message: "x" } } };
    if (url.pathname === "/api/auth/setup-status") return { body: { setup_required: setupRequired, setup_enabled: true } };
    if (url.pathname === "/api/auth/login" && init.method === "POST")
      return loginOk ? { body: { user: owner } } : { status: 401, body: { error: { code: "invalid_credentials", message: "Invalid email or password." } } };
    if (url.pathname === "/api/auth/setup") return { status: 201, body: { user: owner } };
  });
}

const tree = (
  <Routes>
    <Route path="/login" element={<LoginPage />} />
    <Route path="/" element={<p>Dashboard home</p>} />
  </Routes>
);

describe("LoginPage", () => {
  it("signs in and redirects", async () => {
    const calls = setup(false);
    renderWithProviders(tree, { route: "/login" });
    await userEvent.type(await screen.findByLabelText("Email"), owner.email);
    await userEvent.type(screen.getByLabelText("Password"), "Sup3r-Secret-Passw0rd!");
    await userEvent.click(screen.getByRole("button", { name: /sign in/i }));
    expect(await screen.findByText("Dashboard home")).toBeInTheDocument();
    const login = calls.find((c) => c.url.pathname === "/api/auth/login")!;
    expect(JSON.parse(String(login.init.body))).toEqual({ email: owner.email, password: "Sup3r-Secret-Passw0rd!" });
  });

  it("shows server error on bad credentials", async () => {
    setup(false, false);
    renderWithProviders(tree, { route: "/login" });
    await userEvent.type(await screen.findByLabelText("Email"), owner.email);
    await userEvent.type(screen.getByLabelText("Password"), "wrong");
    await userEvent.click(screen.getByRole("button", { name: /sign in/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Invalid email or password.");
  });

  it("shows the one-time owner setup form when no owner exists", async () => {
    setup(true);
    renderWithProviders(tree, { route: "/login" });
    expect(await screen.findByText("Set up MailBox Hub")).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Email"), owner.email);
    await userEvent.type(screen.getByLabelText("Password"), "Sup3r-Secret-Passw0rd!");
    await userEvent.type(screen.getByLabelText("Confirm password"), "different");
    await userEvent.type(screen.getByLabelText("Setup token"), "tok");
    await userEvent.click(screen.getByRole("button", { name: /create owner account/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Passwords do not match.");
    await waitFor(() => expect(screen.queryByText("Dashboard home")).not.toBeInTheDocument());
  });
});
