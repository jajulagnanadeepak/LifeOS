/** The seven Phase 2 workflows, driven through a real browser against the real API and database. */
import { expect, test, type Page } from "@playwright/test";

const stamp = Date.now();
let n = 0;

async function register(page: Page, name = "Eve Tester"): Promise<string> {
  const email = `e2e-${stamp}-${++n}@example.com`;
  await page.goto("/register");
  await page.getByLabel("Full name").fill(name);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill("Secret123");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("heading", { level: 1, name: new RegExp(name.split(" ")[0]!) })).toBeVisible();
  return email;
}

const nav = (page: Page) => page.getByRole("navigation", { name: "Main" });

async function quickAddTask(page: Page, title: string) {
  await page.getByRole("button", { name: /Quick add/ }).first().click();
  const dialog = page.getByRole("dialog", { name: "Quick add" });
  await dialog.getByRole("textbox", { name: "Task" }).fill(title);
  await dialog.getByRole("button", { name: "Add task" }).click();
  await expect(dialog).toBeHidden();
}

function localInput(daysAhead: number, time: string): string {
  const d = new Date(Date.now() + daysAhead * 86_400_000);
  const pad = (x: number) => String(x).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${time}`;
}

test("1. register, create task, add reminder, complete it, dashboard updates", async ({ page }) => {
  await register(page);
  await quickAddTask(page, "Submit report");
  await expect(page.getByText("Submit report").first()).toBeVisible();
  await expect(page.getByText("0 of 1 done")).toBeVisible();

  await nav(page).getByRole("link", { name: "My Day" }).click();
  await page.getByRole("button", { name: /^Submit report/ }).click();
  const sheet = page.getByRole("dialog");
  await sheet.getByRole("button", { name: "Morning of" }).click();
  await expect(sheet.getByLabel("Reminder")).not.toHaveValue("");
  await sheet.getByRole("button", { name: "Save" }).click();
  await expect(sheet).toBeHidden();
  await expect(page.getByLabel("Has a reminder")).toBeVisible();

  await page.getByRole("checkbox", { name: 'Complete "Submit report"' }).click();
  await nav(page).getByRole("link", { name: "Home" }).click();
  await expect(page.getByText("1 of 1 done")).toBeVisible();
});

test("2. note, document upload, search, open document, AI degrades gracefully", async ({ page }) => {
  await register(page);
  await page.getByRole("button", { name: /Quick add/ }).first().click();
  const qa = page.getByRole("dialog", { name: "Quick add" });
  await qa.getByRole("tab", { name: /Note/ }).click();
  await qa.getByRole("textbox", { name: "Title" }).fill("Lease details");
  await qa.getByRole("textbox", { name: "Content" }).fill("Landlord is Mr Rao");
  await qa.getByRole("button", { name: "Save note" }).click();
  await expect(qa).toBeHidden();

  await page.goto("/vault?tab=documents");
  await page.getByLabel("Upload documents").setInputFiles({ name: "lease.txt", mimeType: "text/plain", buffer: Buffer.from("The monthly rent is 25000 INR, due on the 5th.") });
  await expect(page.getByRole("button", { name: /^lease/ })).toBeVisible();

  await page.keyboard.press("Control+k");
  await page.getByPlaceholder(/Search tasks, notes, documents/).fill("rent");
  const option = page.getByRole("option", { name: /lease/ });
  await expect(option).toBeVisible();
  await option.click();
  const docDialog = page.getByRole("dialog");
  await expect(docDialog.getByText("lease.txt", { exact: false }).first()).toBeVisible();
  await expect(docDialog.getByText(/25000 INR/)).toBeVisible();
  await docDialog.getByRole("button", { name: "Close" }).first().click();

  await nav(page).getByRole("link", { name: "Assistant" }).click();
  await expect(page.getByText("AI isn't set up on this server")).toBeVisible();
});

test("3. calendar event linked to a task appears in the upcoming schedule", async ({ page }) => {
  await register(page);
  await quickAddTask(page, "Prepare slides");
  await nav(page).getByRole("link", { name: "Calendar" }).click();
  await page.getByRole("button", { name: /New event/ }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Title").fill("Client presentation");
  await dialog.getByLabel("Starts").fill(localInput(1, "10:00"));
  await dialog.getByLabel("Ends").fill(localInput(1, "11:00"));
  await dialog.getByLabel("Linked task").selectOption({ label: "Prepare slides" });
  await dialog.getByRole("button", { name: "Add event" }).click();
  await expect(dialog).toBeHidden();
  await expect(page.getByRole("button", { name: /Client presentation/ }).first()).toBeVisible();
  await nav(page).getByRole("link", { name: "Home" }).click();
  await expect(page.getByText("Client presentation").first()).toBeVisible();
});

test("4. income, expenses and a budget produce a correct report", async ({ page }) => {
  await register(page);
  await page.goto("/finance?tab=transactions");
  const add = async (kind: "income" | "expense", description: string, amount: string, category: string) => {
    await page.getByRole("button", { name: /^Add$/ }).click();
    const d = page.getByRole("dialog");
    await d.getByLabel("Type").selectOption(kind);
    await d.getByLabel("Amount").fill(amount);
    await d.getByLabel("Description").fill(description);
    await d.getByLabel("Category").fill(category);
    await d.getByRole("button", { name: "Save" }).click();
    await expect(d).toBeHidden();
  };
  await add("income", "Salary", "4000", "salary");
  await add("expense", "Rent", "1500", "bills");
  await add("expense", "Groceries", "300", "food");
  await page.getByRole("tab", { name: "Budgets" }).click();
  await page.getByRole("button", { name: /Budget/ }).click();
  const b = page.getByRole("dialog");
  await b.getByLabel("Monthly amount").fill("2000");
  await b.getByRole("button", { name: "Save" }).click();
  await expect(page.getByText(/90% used/)).toBeVisible();
  await page.getByRole("tab", { name: "Overview" }).click();
  await expect(page.getByText(/4,000\.00/).first()).toBeVisible();
  await expect(page.getByText(/1,800\.00/).first()).toBeVisible();
  await expect(page.getByText(/2,200\.00/).first()).toBeVisible();
  await page.getByRole("tab", { name: "Reports" }).click();
  await expect(page.getByText("bills").first()).toBeVisible();
});

test("5. learning goal and study session update learning progress", async ({ page }) => {
  await register(page);
  await page.goto("/learning?tab=plans");
  await page.getByRole("button", { name: /^Goal$/ }).click();
  const g = page.getByRole("dialog");
  await g.getByLabel("Goal").fill("Learn Power BI basics");
  await g.getByRole("button", { name: "Save" }).click();
  await expect(g).toBeHidden();
  await page.getByRole("tab", { name: "Sessions" }).click();
  await page.getByRole("button", { name: /^Session$/ }).click();
  const s = page.getByRole("dialog");
  await s.getByLabel("Topic").fill("DAX measures");
  await s.getByLabel("Minutes").fill("45");
  await s.getByText("Already done").click();
  await s.getByRole("button", { name: "Save" }).click();
  await expect(s).toBeHidden();
  await page.getByRole("tab", { name: "Overview" }).click();
  const minutes = page.getByText("Minutes this week").locator("..");
  await expect(minutes).toContainText("45");
  await expect(page.getByText("Learn Power BI basics")).toBeVisible();
});

test("6. a repeating task schedules its next occurrence exactly once", async ({ page }) => {
  await register(page);
  await page.goto("/my-day");
  await page.getByRole("button", { name: /New task/ }).click();
  const sheet = page.getByRole("dialog");
  await sheet.getByLabel("Title").fill("Take vitamins");
  await sheet.getByLabel("Repeat").selectOption("daily");
  await sheet.getByRole("button", { name: "Add task" }).click();
  await expect(sheet).toBeHidden();
  const box = page.getByRole("checkbox", { name: 'Complete "Take vitamins"' });
  await box.click();
  // Undo and redo the completion: still only one next instance.
  await page.getByText("Completed today ▸").click();
  await page.getByRole("checkbox", { name: 'Mark "Take vitamins" as not done' }).first().click();
  await page.getByRole("checkbox", { name: 'Complete "Take vitamins"' }).first().click();
  await page.getByRole("tab", { name: "Upcoming" }).click();
  await expect(page.getByRole("button", { name: /^Take vitamins/ })).toHaveCount(1);
  await expect(page.getByText(/Tomorrow/).first()).toBeVisible();
});

test("7. export a backup, validate it and restore it into another account", async ({ page, browser }) => {
  await register(page);
  await quickAddTask(page, "Exported task");
  await page.goto("/settings?tab=data");
  await page.getByText("Include uploaded documents").click(); // JSON backup
  const [download] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: /Download backup/ }).click()]);
  const file = await download.path();
  expect(download.suggestedFilename()).toMatch(/lifeos-backup.*\.json$/);

  const ctx = await browser.newContext();
  const other = await ctx.newPage();
  await register(other, "Rita Restore");
  await other.goto("/settings?tab=data");
  await other.getByLabel("Backup file").setInputFiles(file);
  await expect(other.getByText("Different account")).toBeVisible();
  await other.getByRole("button", { name: /Restore \d+ records/ }).click();
  await expect(other.getByText(/records restored/)).toBeVisible();
  await other.goto("/my-day?tab=all");
  await expect(other.getByRole("button", { name: /^Exported task/ })).toBeVisible();
  await ctx.close();
});
