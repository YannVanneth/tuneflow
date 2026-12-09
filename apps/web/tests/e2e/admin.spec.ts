import { expect, test } from "@playwright/test";
import { ADMIN, MEMBER, mockConnectionTests, signIn } from "./helpers";

// Runs after setup.spec (Playwright project dependency): the admin exists and the wizard is finished.
test.describe.configure({ mode: "serial" });

test("admin adds member with default budget 20", async ({ page }) => {
  await signIn(page, ADMIN);
  await page.getByRole("link", { name: "Team" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Team" })).toBeVisible();

  await page.getByRole("button", { name: "Add member" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Name").fill(MEMBER.name);
  await dialog.getByLabel("Email").fill(MEMBER.email);
  await dialog.getByLabel("Password").fill(MEMBER.password);
  await dialog.getByRole("button", { name: "Add member" }).click();

  const row = page.getByRole("row", { name: new RegExp(MEMBER.email) });
  await expect(row).toBeVisible();
  await expect(row).toContainText("$20.00");
  await expect(row).toContainText("Member");
});

test("member is redirected from admin", async ({ page }) => {
  await signIn(page, MEMBER);
  await expect(page.getByRole("link", { name: "Projects" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Settings" })).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Team" })).toHaveCount(0);

  await page.goto("/admin/settings");
  await expect(page).toHaveURL(/\/$/);
  await expect(page.getByRole("link", { name: "Settings" })).toHaveCount(0);
});

test("banner shows when Vast key missing and disappears after saving", async ({ page }) => {
  // The wizard already stored a Vast key and a stored key can't be cleared, so the status starts out faked as
  // "Vast missing" until the admin saves a new key; from then on the real status is shown.
  let saved = false;
  page.on("request", (r) => {
    if (r.method() === "PUT" && r.url().endsWith("/api/settings/vast")) saved = true;
  });
  await page.route("**/api/settings/status", async (route) => {
    if (saved) return route.continue();
    const real = await (await route.fetch()).json();
    await route.fulfill({ json: { ...real, vast: false } });
  });
  await mockConnectionTests(page);

  await signIn(page, ADMIN);
  const banner = page.getByRole("status").filter({ hasText: "Connect Vast.ai to start training" });
  await expect(banner).toBeVisible();
  await banner.getByRole("link", { name: "Open settings" }).click();
  await expect(page).toHaveURL(/\/admin\/settings$/);

  const vast = page.getByRole("region", { name: "Vast.ai" });
  await vast.getByLabel("Vast.ai API key").fill("vast-key-456");
  await vast.getByRole("button", { name: "Save" }).click();
  await expect(page.getByText("Connect Vast.ai to start training")).toHaveCount(0);
});

test("switching to ខ្មែរ shows Khmer nav labels and html lang=km", async ({ page }) => {
  await signIn(page, ADMIN);
  await page.getByRole("button", { name: "ខ្មែរ" }).click();
  await expect(page.locator("html")).toHaveAttribute("lang", "km");
  await expect(page.getByRole("link", { name: "គម្រោង", exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: "ការកំណត់", exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: "ក្រុម", exact: true })).toBeVisible();
});

test("sidebar links to Notifications and Admin Settings has Telegram card with Test", async ({ page }) => {
  await mockConnectionTests(page);
  await signIn(page, ADMIN);

  await page.getByRole("link", { name: "Notifications" }).click();
  await expect(page).toHaveURL(/\/account\/notifications$/);
  await expect(page.getByRole("heading", { level: 1, name: "Notifications" })).toBeVisible();

  await page.getByRole("link", { name: "Settings", exact: true }).click();
  await expect(page).toHaveURL(/\/admin\/settings$/);

  const telegram = page.getByRole("region", { name: "Telegram" });
  await expect(telegram).toBeVisible();
  await expect(telegram).toContainText("In Telegram, talk to @BotFather, send /newbot, copy the token");
  await telegram.getByLabel("Telegram bot token").fill("123456:test-token");
  await telegram.getByRole("button", { name: "Test" }).click();
  await expect(telegram.getByText("Connected (test double).")).toBeVisible();
});
