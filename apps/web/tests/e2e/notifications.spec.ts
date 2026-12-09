import { expect, test } from "@playwright/test";
import { ADMIN, signIn } from "./helpers";

test.describe.configure({ mode: "serial" });

test("user configures Discord notifications, secret is not returned on reload, and Test shows API message verbatim", async ({ page }) => {
  await signIn(page, ADMIN);
  await page.goto("/account/notifications");
  await expect(page.getByRole("heading", { level: 1, name: "Notifications" })).toBeVisible();

  // Pick Discord and verify plain instructions
  await page.getByRole("radio", { name: /Discord/i }).click();
  await expect(
    page.getByText("In Discord: Server settings → Integrations → Webhooks → New webhook → Copy URL"),
  ).toBeVisible();

  // Save a Discord webhook URL and toggle off "When it fails"
  const secretUrl = "https://discord.com/api/webhooks/12345/not-a-real-secret";
  await page.getByLabel("Discord webhook URL").fill(secretUrl);
  const failSwitch = page.getByRole("switch", { name: "When it fails" });
  await expect(failSwitch).toHaveAttribute("aria-checked", "true");
  await failSwitch.click();
  await expect(failSwitch).toHaveAttribute("aria-checked", "false");

  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByText("Already saved. Leave this blank to keep it, or paste a new one.")).toBeVisible();

  // Reload and confirm state persisted while the secret URL is never returned
  await page.reload();
  await expect(page.getByRole("radio", { name: /Discord/i })).toHaveAttribute("aria-checked", "true");
  await expect(page.getByLabel("Discord webhook URL")).toHaveValue("");
  await expect(page.getByRole("switch", { name: "When it fails" })).toHaveAttribute("aria-checked", "false");
  await expect(page.locator("body")).not.toContainText(secretUrl);

  // Live SSRF check against the real API via Test button (no external network call)
  await page.getByRole("radio", { name: /Webhook/i }).click();
  await page.getByLabel("Webhook URL").fill("https://127.0.0.1/internal");
  await page.getByRole("button", { name: "Test" }).click();
  await expect(
    page.getByText("This address points to a private or local network and cannot be used."),
  ).toBeVisible();
});
