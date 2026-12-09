import { expect, type Page } from "@playwright/test";

export const ADMIN = { name: "Sokha Admin", email: "admin@example.com", password: "admin pass 123" };
export const MEMBER = { name: "Dara Member", email: "dara@example.com", password: "member pass 123" };

/** Answer every connection test with `ok` so no real outside service is called. */
export async function mockConnectionTests(page: Page, ok = true) {
  await page.route("**/api/settings/*/test", (route) =>
    route.fulfill({ json: { ok, message: ok ? "Connected (test double)." : "That key was not accepted." } }),
  );
}

export async function signIn(page: Page, who: { email: string; password: string }) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(who.email);
  await page.getByLabel("Password").fill(who.password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/$/);
}
