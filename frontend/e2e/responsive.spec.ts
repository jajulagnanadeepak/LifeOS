/** Every main page renders without horizontal overflow on a phone and a tablet. */
import { expect, test } from "@playwright/test";

const PAGES = ["/", "/my-day", "/calendar", "/briefing", "/assistant", "/vault", "/vault?tab=documents", "/learning", "/finance", "/tools", "/tools?tool=calculator", "/automations", "/notifications", "/settings", "/focus"];

for (const vp of [
  { name: "small-android", width: 360, height: 740 },
  { name: "phone", width: 390, height: 844 },
  { name: "tablet", width: 820, height: 1180 },
  { name: "tablet-landscape", width: 1024, height: 768 },
  { name: "full-hd", width: 1920, height: 1080 },
]) {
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
      if (path !== "/focus") await expect(page.getByRole("navigation", { name: vp.width >= 1024 ? "Main" : "Primary" })).toBeVisible();
    }
    expect(problems).toEqual([]);
    // Quick add is always reachable (bottom bar below 1024px, header button above).
    await page.goto("/");
    const quick = vp.width >= 1024 ? page.getByRole("banner").getByRole("button", { name: /Quick add/ }) : page.getByRole("navigation", { name: "Primary" }).getByRole("button", { name: "Quick add" });
    await quick.click();
    await expect(page.getByRole("dialog", { name: "Quick add" })).toBeVisible();
  });
}
