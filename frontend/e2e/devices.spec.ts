/** Touch-device checks (Android phone and iPad emulation): navigation, forms, Quick Add,
 *  calendar, documents, charts and modals must work and stay inside the screen. */
import { expect, test, type Locator, type Page } from "@playwright/test";

async function register(page: Page) {
  await page.goto("/register");
  await page.getByLabel("Full name").fill("Dev Ice");
  await page.getByLabel("Email").fill(`e2e-device-${test.info().project.name}-${Date.now()}@example.com`);
  await page.getByLabel("Password").fill("Secret123");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("heading", { level: 1, name: /Dev/ })).toBeVisible();
}

async function expectInsideViewport(page: Page, el: Locator) {
  const vp = page.viewportSize();
  expect(vp).toBeTruthy();
  if (!vp) return;
  // Sheets slide in with a CSS transform; poll until the element has settled inside the screen.
  await expect
    .poll(async () => {
      const b = await el.boundingBox();
      if (!b) return "not rendered";
      const fits = b.x >= -1 && b.x + b.width <= vp.width + 1 && b.y >= -1 && b.y + b.height <= vp.height + 1;
      return fits ? "inside" : `outside: x=${Math.round(b.x)} y=${Math.round(b.y)} w=${Math.round(b.width)} h=${Math.round(b.height)}`;
    }, { timeout: 5000 })
    .toBe("inside");
}

async function noOverflow(page: Page) {
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(1);
}

test("touch navigation, Quick Add, forms and modals", async ({ page }) => {
  await register(page);
  const bar = page.getByRole("navigation", { name: "Primary" });
  await expect(bar).toBeVisible();

  // Quick Add from the bottom bar: the dialog fits the screen and the form works with taps.
  await bar.getByRole("button", { name: "Quick add" }).tap();
  const dialog = page.getByRole("dialog", { name: "Quick add" });
  await expectInsideViewport(page, dialog);
  await dialog.getByRole("textbox", { name: "Task" }).fill("Buy groceries");
  await dialog.getByRole("button", { name: "Add task" }).tap();
  await expect(dialog).toBeHidden();

  // Bottom bar navigation.
  await bar.getByRole("link", { name: "My Day" }).tap();
  await expect(page.getByRole("heading", { level: 1, name: "My Day" })).toBeVisible();
  await noOverflow(page);
  // The task editor opens as a bottom sheet on phones (side sheet on wide screens) and fits.
  await page.getByRole("button", { name: /^Buy groceries/ }).tap();
  const sheet = page.getByRole("dialog");
  await expectInsideViewport(page, sheet);
  await sheet.getByRole("button", { name: "Cancel" }).tap();

  // "More" opens the full menu.
  await bar.getByRole("button", { name: "More" }).tap();
  const menu = page.getByRole("navigation", { name: "Main" });
  await menu.getByRole("link", { name: "Finance" }).tap();
  await expect(page.getByRole("heading", { level: 1, name: "Finance" })).toBeVisible();
  await noOverflow(page);
});

test("calendar, documents and charts on a touch device", async ({ page }) => {
  await register(page);

  // Calendar: phone defaults to the agenda view; creating an event works.
  await page.goto("/calendar");
  const views = page.getByRole("radiogroup", { name: "Calendar view" });
  await expect(views).toBeVisible();
  await page.getByRole("button", { name: /New event/ }).tap();
  const ev = page.getByRole("dialog");
  await expectInsideViewport(page, ev);
  await ev.getByLabel("Title").fill("Dentist");
  const d = new Date(Date.now() + 86_400_000);
  const pad = (n: number) => String(n).padStart(2, "0");
  await ev.getByLabel("Starts").fill(`${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T10:00`);
  await ev.getByRole("button", { name: "Add event" }).tap();
  await expect(ev).toBeHidden();
  await views.getByRole("radio", { name: "Month" }).tap();
  await expect(page.locator(".fc-daygrid-body")).toBeVisible();
  await noOverflow(page);

  // Documents: upload and open the preview dialog.
  await page.goto("/vault?tab=documents");
  await page.getByLabel("Upload documents").setInputFiles({ name: "notes.txt", mimeType: "text/plain", buffer: Buffer.from("Phone upload works") });
  await page.getByRole("button", { name: /^notes/ }).tap();
  const doc = page.getByRole("dialog");
  await expectInsideViewport(page, doc);
  await expect(doc.getByText("Phone upload works")).toBeVisible();
  await doc.getByRole("button", { name: "Close" }).first().tap();
  await noOverflow(page);

  // Charts: add income/expense and open reports; the chart renders inside the screen.
  for (const [kind, desc, amount] of [["income", "Pay", "1000"], ["expense", "Food", "200"]] as const) {
    await page.goto("/finance?tab=transactions");
    await page.getByRole("button", { name: /^Add$/ }).tap();
    const t = page.getByRole("dialog");
    await t.getByLabel("Type").selectOption(kind);
    await t.getByLabel("Amount").fill(amount);
    await t.getByLabel("Description").fill(desc);
    await t.getByRole("button", { name: "Save" }).tap();
    await expect(t).toBeHidden();
  }
  await page.goto("/finance?tab=reports");
  const chart = page.getByRole("img", { name: "Income and expenses by month" });
  await expect(chart.locator("svg").first()).toBeVisible();
  await expectInsideViewport(page, chart);
  await noOverflow(page);
});
