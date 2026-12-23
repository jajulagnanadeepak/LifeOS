import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { aiOn, mockApi, renderApp } from "./utils";

describe("My Day (tasks)", () => {
  it("shows today's progress, tabs and creates a quick task", async () => {
    const { calls } = mockApi({ signedIn: true });
    renderApp("/my-day");
    expect(await screen.findByRole("heading", { level: 1, name: "My Day" })).toBeInTheDocument();
    for (const tab of ["My Day", "Upcoming", "All tasks", "Projects", "Done"]) expect(screen.getByRole("tab", { name: tab })).toBeInTheDocument();
    expect(await screen.findByText("Nothing due today")).toBeInTheDocument();
    await userEvent.type(screen.getByRole("textbox", { name: "Quick task" }), "Water the plants{Enter}");
    await waitFor(() => expect(calls.find((c) => c.method === "POST" && c.path === "/tasks")?.body).toMatchObject({ title: "Water the plants" }));
  });

  it("opens the full editor with recurrence and reminder fields", async () => {
    mockApi({ signedIn: true });
    renderApp("/my-day");
    await userEvent.click(await screen.findByRole("button", { name: /New task/ }));
    const sheet = await screen.findByRole("dialog");
    expect(within(sheet).getByRole("heading", { name: "New task" })).toBeInTheDocument();
    expect(within(sheet).getByLabelText("Repeat")).toBeInTheDocument();
    expect(within(sheet).getByLabelText("Reminder")).toBeInTheDocument();
    await userEvent.click(within(sheet).getByRole("button", { name: "Add task" }));
    expect(await within(sheet).findByText("Give the task a title")).toBeInTheDocument();
  });

  it("lists projects with an empty state", async () => {
    mockApi({ signedIn: true });
    renderApp("/my-day?tab=projects");
    expect(await screen.findByText("No projects yet")).toBeInTheDocument();
  });
});

describe("Calendar", () => {
  it("renders the view switcher and toolbar", async () => {
    mockApi({ signedIn: true });
    renderApp("/calendar");
    expect(await screen.findByRole("heading", { level: 1, name: "Calendar" })).toBeInTheDocument();
    const views = await screen.findByRole("radiogroup", { name: "Calendar view" });
    for (const v of ["Day", "Week", "Month", "Agenda"]) expect(within(views).getByRole("radio", { name: v })).toBeInTheDocument();
    expect(await screen.findByText("Nothing scheduled")).toBeInTheDocument();
  });
});

describe("Assistant", () => {
  it("explains how to configure AI instead of faking answers", async () => {
    mockApi({ signedIn: true });
    renderApp("/assistant");
    expect(await screen.findByText("AI isn't set up on this server")).toBeInTheDocument();
    expect(screen.getByText(/GROQ_API_KEY/)).toBeInTheDocument();
    expect(screen.queryByText(/GEMINI_API_KEY/)).not.toBeInTheDocument();
  });

  it("asks for consent before using personal data", async () => {
    mockApi({ signedIn: true, ai: aiOn });
    renderApp("/assistant");
    const mode = await screen.findByRole("combobox", { name: "Assistant mode" });
    await userEvent.selectOptions(mode, "personal");
    expect(await screen.findByText("Allow the assistant to use your data?")).toBeInTheDocument();
    expect(screen.getByText(/sent to the AI provider \(Groq\)/)).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Message" })).toBeDisabled();
  });
});

describe("My Vault", () => {
  it("has notes, ideas, bookmarks and documents", async () => {
    mockApi({ signedIn: true });
    renderApp("/vault?tab=documents");
    expect(await screen.findByText("No documents yet")).toBeInTheDocument();
    expect(screen.getByText("Drop files here")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: /Bookmarks/ }));
    expect(await screen.findByText("No bookmarks yet")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: /Ideas/ }));
    expect(await screen.findByText("No ideas here")).toBeInTheDocument();
  });

  it("validates bookmark addresses before saving", async () => {
    const { calls } = mockApi({ signedIn: true });
    renderApp("/vault?tab=bookmarks");
    await userEvent.click(await screen.findByRole("button", { name: /Add link/ }));
    const dialog = await screen.findByRole("dialog");
    await userEvent.type(within(dialog).getByLabelText("Web address"), "javascript:alert(1)");
    await userEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(await within(dialog).findByText(/full address/)).toBeInTheDocument();
    expect(calls.some((c) => c.method === "POST" && c.path === "/bookmarks")).toBe(false);
  });
});

describe("Finance", () => {
  it("shows an honest overview and validates transactions", async () => {
    const { calls } = mockApi({ signedIn: true });
    renderApp("/finance");
    expect(await screen.findByText("No transactions this month")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: "Transactions" }));
    await userEvent.click(await screen.findByRole("button", { name: /^Add$/ }));
    const dialog = await screen.findByRole("dialog");
    await userEvent.type(within(dialog).getByLabelText("Description"), "Coffee");
    await userEvent.type(within(dialog).getByLabelText("Amount"), "abc");
    await userEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(await within(dialog).findByText("Enter an amount like 12.50")).toBeInTheDocument();
    await userEvent.clear(within(dialog).getByLabelText("Amount"));
    await userEvent.type(within(dialog).getByLabelText("Amount"), "4.50");
    await userEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(calls.find((c) => c.method === "POST" && c.path === "/finance/transactions")?.body).toMatchObject({ description: "Coffee", amount: "4.50", kind: "expense" }));
  });
});

describe("Tools", () => {
  it("counts words and formats JSON", async () => {
    mockApi({ signedIn: true });
    renderApp("/tools?tool=word-counter");
    await userEvent.type(await screen.findByLabelText("Your text"), "one two three");
    expect(screen.getByText("Words").nextSibling).toHaveTextContent("3");
  });

  it("reports invalid JSON", async () => {
    mockApi({ signedIn: true });
    renderApp("/tools?tool=json");
    const input = await screen.findByLabelText("JSON");
    await userEvent.click(input);
    await userEvent.paste("{bad json}");
    await userEvent.click(screen.getByRole("button", { name: "Format" }));
    expect(await screen.findByRole("status")).not.toHaveTextContent("Valid JSON");
  });

  it("evaluates the calculator without eval", async () => {
    mockApi({ signedIn: true });
    renderApp("/tools?tool=calculator");
    await userEvent.type(await screen.findByLabelText("Expression"), "(2+3)*4{Enter}");
    await waitFor(() => expect(screen.getByLabelText("Expression")).toHaveValue("20"));
  });
});

describe("Automations", () => {
  it("offers templates that open a reviewable editor", async () => {
    mockApi({ signedIn: true });
    renderApp("/automations");
    await userEvent.click(await screen.findByRole("button", { name: /Sunday weekly review/ }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText(/Every Sun at 18:00/)).toBeInTheDocument();
  });
});

describe("Settings", () => {
  it("has data backup, restore and account deletion", async () => {
    mockApi({ signedIn: true });
    renderApp("/settings?tab=data");
    expect(await screen.findByRole("button", { name: /Download backup/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Choose backup file/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Delete my account/ })).toBeInTheDocument();
  });

  it("is honest that email isn't configured", async () => {
    mockApi({ signedIn: true });
    renderApp("/settings?tab=notifications");
    expect(await screen.findByText(/Email isn't configured on this server/)).toBeInTheDocument();
    expect(screen.getByRole("switch", { name: "Budgets" })).toBeChecked();
  });
});

describe("Quick add", () => {
  it("captures events and links, and has no AI box without AI", async () => {
    const { calls } = mockApi({ signedIn: true });
    renderApp("/");
    await screen.findByText("Nothing due today");
    await userEvent.keyboard("q");
    const dialog = await screen.findByRole("dialog", { name: "Quick add" });
    expect(within(dialog).queryByRole("textbox", { name: "Describe what to capture" })).not.toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole("tab", { name: /Event/ }));
    await userEvent.type(within(dialog).getByRole("textbox", { name: "Event" }), "Team lunch");
    await userEvent.click(within(dialog).getByRole("button", { name: "Add event" }));
    await waitFor(() => expect(calls.find((c) => c.method === "POST" && c.path === "/events")?.body).toMatchObject({ title: "Team lunch", all_day: false }));
  });

  it("interprets natural language with AI and lets the user edit before saving", async () => {
    const { calls } = mockApi({
      signedIn: true,
      ai: aiOn,
      extra: (url) => (url.pathname.endsWith("/ai/quick-capture") ? { body: { kind: "reminder", fields: { title: "Review my project", datetime: "2027-01-05T09:00" }, explanation: "Tomorrow at 9 AM" } } : undefined),
    });
    renderApp("/");
    await screen.findByText("Nothing due today");
    await userEvent.keyboard("q");
    const dialog = await screen.findByRole("dialog", { name: "Quick add" });
    await userEvent.type(within(dialog).getByRole("textbox", { name: "Describe what to capture" }), "Remind me tomorrow at 9 AM to review my project");
    await userEvent.click(within(dialog).getByRole("button", { name: /Interpret/ }));
    expect(await within(dialog).findByText(/Review and edit below/)).toBeInTheDocument();
    expect(within(dialog).getByRole("textbox", { name: "Remind me to" })).toHaveValue("Review my project");
    expect(calls.some((c) => c.method === "POST" && c.path === "/reminders")).toBe(false); // nothing saved yet
    await userEvent.click(within(dialog).getByRole("button", { name: "Set reminder" }));
    await waitFor(() => expect(calls.find((c) => c.method === "POST" && c.path === "/reminders")?.body).toMatchObject({ title: "Review my project", remind_at: "2027-01-05T09:00:00.000Z" }));
  });
});

describe("Other pages", () => {
  it("renders notifications, briefing and learning empty states", async () => {
    mockApi({ signedIn: true });
    const { unmount } = renderApp("/notifications");
    expect(await screen.findByText("You're all caught up")).toBeInTheDocument();
    unmount();
    const b = renderApp("/briefing");
    expect(await screen.findByText("A clear day")).toBeInTheDocument();
    b.unmount();
    renderApp("/learning");
    expect(await screen.findByText("Start your learning journey")).toBeInTheDocument();
  });

  it("has a mobile bottom bar with Quick add", async () => {
    mockApi({ signedIn: true });
    renderApp("/");
    const bar = await screen.findByRole("navigation", { name: "Primary" });
    expect(within(bar).getByRole("button", { name: "Quick add" })).toBeInTheDocument();
    expect(within(bar).getByRole("link", { name: /Calendar/ })).toBeInTheDocument();
  });
});
