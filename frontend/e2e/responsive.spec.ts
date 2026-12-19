/** Every main page renders without horizontal overflow on a phone and a tablet. */
import { expect, test } from "@playwright/test";

const PAGES = ["/", "/my-day", "/calendar", "/briefing", "/assistant", "/vault", "/vault?tab=documents", "/learning", "/finance", "/tools", "/tools?tool=calculator", "/automations", "/notifications", "/settings", "/focus"];

for (const vp of [{ name: "phone", width: 390, height: 844 }, { name: "tablet", width: 820, height: 1180 }]) {
  test(`no horizontal overflow on ${vp.name}`, async ({ page }) => {
    await page.setViewportSize({ width: vp.width, height: vp.height });
    await page.goto("/register");
    await page.getByLabel("Full name").fill("Mo Bile");
    await page.getByLabel("Email").fill(`e2e-mobile-${vp.name}-${Date.now()}@example.com`);
    await page.getByLabel("Password").fill("Secret123");
    await page.getByRole("button", { name: "Create account" }).click();
    await expect(page.getByRole("heading", { level: 1, name: /Mo/ })).toBeVisible();
    const problems: string[] = [];
    for (const path of PAGES) {
      await page.goto(path);
      await page.waitForLoadState("networkidle");
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
      if (overflow > 1) problems.push(`${path} overflows by ${overflow}px`);
      if (path !== "/focus") await expect(page.getByRole("navigation", { name: "Primary" })).toBeVisible();
    }
    expect(problems).toEqual([]);
    // Quick add is always reachable from the bottom bar.
    await page.goto("/");
    await page.getByRole("navigation", { name: "Primary" }).getByRole("button", { name: "Quick add" }).click();
    await expect(page.getByRole("dialog", { name: "Quick add" })).toBeVisible();
  });
}
