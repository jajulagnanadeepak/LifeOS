import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { useThemeStore } from "@/stores/theme";
import { mockApi, renderApp } from "./utils";

describe("routing and auth guards", () => {
  it("redirects signed-out visitors from private pages to login", async () => {
    mockApi({ signedIn: false });
    const { router } = renderApp("/finance");
    expect(await screen.findByRole("heading", { name: "Welcome back" })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/login");
  });

  it("renders the app shell and dashboard empty states for a signed-in user", async () => {
    mockApi({ signedIn: true });
    renderApp("/");
    expect(await screen.findByRole("heading", { level: 1, name: /Ada/ })).toBeInTheDocument();
    expect(await screen.findByText("Nothing due today")).toBeInTheDocument();
    expect(screen.getByText("No upcoming reminders")).toBeInTheDocument();
    expect(screen.getByText("No expenses this month")).toBeInTheDocument();
    // Every widget shows an honest empty state; no fabricated numbers.
    expect(await screen.findByText("No upcoming events")).toBeInTheDocument();
    expect(await screen.findByText("No documents yet")).toBeInTheDocument();
    expect(await screen.findByText("No learning activity yet")).toBeInTheDocument();
    expect(screen.getByText("No tasks planned for today")).toBeInTheDocument();
    expect(screen.getByText("Your workspace is ready. Start by capturing something with Quick add.")).toBeInTheDocument();
  });

  it("sends signed-in users away from the login page", async () => {
    mockApi({ signedIn: true });
    const { router } = renderApp("/login");
    await waitFor(() => expect(router.state.location.pathname).toBe("/"));
  });
});

describe("navigation", () => {
  it("navigates between sections from the sidebar", async () => {
    mockApi({ signedIn: true });
    const { router } = renderApp("/");
    const nav = await screen.findByRole("navigation", { name: "Main" });
    await userEvent.click(within(nav).getByRole("link", { name: /My Day/ }));
    expect(await screen.findByRole("heading", { level: 1, name: "My Day" })).toBeInTheDocument();
    await userEvent.click(within(nav).getByRole("link", { name: /Calendar/ }));
    expect(await screen.findByRole("heading", { level: 1, name: "Calendar" })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/calendar");
    for (const [label, heading] of [[/My Vault/, "My Vault"], [/Finance/, "Finance"], [/Tools/, "Tools"], [/Automations/, "Automations"], [/Learning/, "Learning & Career"], [/Briefing/, "Briefing"]] as const) {
      await userEvent.click(within(nav).getByRole("link", { name: label }));
      expect(await screen.findByRole("heading", { level: 1, name: heading })).toBeInTheDocument();
    }
  });
});

describe("authentication forms", () => {
  it("validates the login form before calling the API", async () => {
    const { calls } = mockApi({ signedIn: false });
    renderApp("/login");
    await userEvent.click(await screen.findByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("Enter a valid email address")).toBeInTheDocument();
    expect(screen.getByText("Enter your password")).toBeInTheDocument();
    expect(calls.some((c) => c.path === "/auth/login")).toBe(false);
  });

  it("shows the server error when credentials are wrong", async () => {
    mockApi({
      signedIn: false,
      extra: (url) => (url.pathname.endsWith("/auth/login") ? { status: 401, body: { error: { code: "unauthorized", message: "Incorrect email or password" } } } : undefined),
    });
    renderApp("/login");
    await userEvent.type(await screen.findByLabelText("Email"), "ada@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "Wrong1234");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Incorrect email or password");
  });

  it("enforces the password rule on registration", async () => {
    mockApi({ signedIn: false });
    renderApp("/register");
    await userEvent.type(await screen.findByLabelText("Full name"), "Ada");
    await userEvent.type(screen.getByLabelText("Email"), "ada@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "letters");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    expect(await screen.findByText("Use at least 8 characters")).toBeInTheDocument();
  });

  it("registers with the browser timezone and lands on the dashboard", async () => {
    const { calls } = mockApi({
      signedIn: false,
      extra: (url) =>
        url.pathname.endsWith("/auth/register")
          ? { status: 201, body: { access_token: "t", token_type: "bearer", expires_in: 900, user: { id: "u1", email: "ada@example.com", full_name: "Ada Lovelace", avatar_url: null, created_at: "2026-01-01T00:00:00Z", last_login_at: null } } }
          : undefined,
    });
    const { router } = renderApp("/register");
    await userEvent.type(await screen.findByLabelText("Full name"), "Ada Lovelace");
    await userEvent.type(screen.getByLabelText("Email"), "ada@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "Secret123");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    await waitFor(() => expect(router.state.location.pathname).toBe("/"));
    const body = calls.find((c) => c.path === "/auth/register")?.body as Record<string, string>;
    expect(body.timezone).toBeTruthy();
    expect(body.email).toBe("ada@example.com");
  });
});

describe("theme switching", () => {
  it("applies the dark class and saves the preference to the account", async () => {
    const { calls } = mockApi({ signedIn: true });
    renderApp("/settings?tab=appearance");
    const dark = await screen.findByRole("radio", { name: /Dark/ });
    await userEvent.click(dark);
    expect(useThemeStore.getState().theme).toBe("dark");
    await waitFor(() => expect(document.documentElement).toHaveClass("dark"));
    await waitFor(() => expect(calls.some((c) => c.method === "PATCH" && (c.body as { theme?: string })?.theme === "dark")).toBe(true));
    await userEvent.click(screen.getByRole("radio", { name: /Light/ }));
    await waitFor(() => expect(document.documentElement).not.toHaveClass("dark"));
  });
});

describe("quick add", () => {
  it("opens with the keyboard shortcut and validates before submitting", async () => {
    const { calls } = mockApi({ signedIn: true });
    renderApp("/");
    await screen.findByText("Nothing due today");
    await act(async () => {
      await userEvent.keyboard("q");
    });
    const dialog = await screen.findByRole("dialog", { name: "Quick add" });
    await userEvent.clear(within(dialog).getByRole("textbox", { name: "Task" }));
    await userEvent.click(within(dialog).getByRole("button", { name: "Add task" }));
    expect(await within(dialog).findByText("Give it a title")).toBeInTheDocument();
    expect(calls.some((c) => c.method === "POST" && c.path === "/tasks")).toBe(false);
    await userEvent.type(within(dialog).getByRole("textbox", { name: "Task" }), "Buy milk");
    await userEvent.click(within(dialog).getByRole("button", { name: "Add task" }));
    await waitFor(() => expect(calls.find((c) => c.method === "POST" && c.path === "/tasks")?.body).toMatchObject({ title: "Buy milk" }));
  });
});
