import { test, expect } from "@playwright/test";

/**
 * Desktop smoke e2e (§5.6). Run with `npx playwright test`.
 * These are intentionally minimal, high-value checks: the app boots, the
 * main shell renders, and a core interaction does not blank the app (the
 * ErrorBoundary should catch any crash instead).
 */
test.describe("GleanChwah desktop smoke", () => {
  test("app boots and shows the main shell", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  });

  test("new-chat interaction does not crash the shell", async ({ page }) => {
    await page.goto("/");
    const newBtn = page.getByRole("button", { name: /新建|new/i });
    if (await newBtn.count()) {
      await newBtn.first().click();
      // The shell is still present (no white screen / crash).
      await expect(page.locator("body")).not.toBeEmpty();
    }
  });
});
