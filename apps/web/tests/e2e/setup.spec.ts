import { expect, test, type BrowserContext, type Page } from "@playwright/test";
import { ADMIN, mockConnectionTests } from "./helpers";

// One fresh install, walked through in order. The first two tests share a browser so the admin's session carries on.
test.describe.configure({ mode: "serial" });

let context: BrowserContext;
let page: Page;
let adminPosts = 0;

test.beforeAll(async ({ browser }) => {
  context = await browser.newContext();
  page = await context.newPage();
  await mockConnectionTests(page);
  page.on("request", (r) => {
    if (r.method() === "POST" && r.url().endsWith("/api/setup/admin")) adminPosts++;
  });
});
test.afterAll(() => context.close());

const heading = (name: string | RegExp) => page.getByRole("heading", { level: 1, name });

test("wizard resumes after reload", async () => {
  await page.goto("/");
  await expect(page).toHaveURL(/\/setup$/);
  await expect(heading("Create the admin account")).toBeVisible();

  await page.getByLabel("Your name").fill(ADMIN.name);
  await page.getByLabel("Email").fill(ADMIN.email);
  await page.getByLabel("Password").fill(ADMIN.password);
  await page.getByRole("button", { name: "Create account" }).click();

  await expect(heading("Public address")).toBeVisible();
  await page.getByRole("combobox", { name: "How people reach this app" }).click();
  await page.getByRole("option", { name: /My own web address/ }).click();
  await page.getByLabel("Your web address").fill("https://tuneflow.example.com");
  await page.getByRole("button", { name: "Test" }).click();
  await expect(page.getByText("Connected (test double).")).toBeVisible();
  await page.getByRole("button", { name: "Save & continue" }).click();

  await expect(heading("Vast.ai")).toBeVisible();
  await page.getByLabel("Vast.ai API key").fill("vast-key-123");
  await page.getByRole("button", { name: "Save & continue" }).click();
  await expect(heading("AI provider")).toBeVisible();

  await page.reload();
  await expect(heading("AI provider")).toBeVisible();
  expect(adminPosts).toBe(1);
});

test("fresh install walks wizard to done", async () => {
  // The AI provider can be connected later: skipping it finishes setup and leaves a reminder on the home page.
  await page.getByRole("button", { name: "Skip for now" }).click();

  await expect(heading("Google Drive")).toBeVisible();
  await expect(page.getByText(/\/api\/integrations\/google\/callback$/)).toBeVisible();
  await page.getByRole("button", { name: "Skip" }).click();

  await expect(heading("Hugging Face")).toBeVisible();
  await page.getByRole("button", { name: "Skip" }).click();

  await expect(heading("Team defaults")).toBeVisible();
  await page.getByRole("button", { name: "Save & continue" }).click();

  await expect(page.getByRole("heading", { name: "Your team space is ready" })).toBeVisible();
  // English pages carry no Khmer sub-labels.
  await expect(page.getByText("រួចរាល់ហើយ!")).toHaveCount(0);
  await page.getByRole("button", { name: "Go to my workspace" }).click();

  await expect(page).toHaveURL(/\/$/);
  await expect(page.getByText(ADMIN.name)).toBeVisible();
  await expect(page.getByText("Connect an AI provider to create training examples")).toBeVisible();
  expect(adminPosts).toBe(1);
});

test("after setup anonymous user goes to /login", async ({ page: anon }) => {
  await anon.goto("/setup");
  await expect(anon).toHaveURL(/\/login$/);
  await anon.goto("/");
  await expect(anon).toHaveURL(/\/login$/);
});

test("login with wrong password shows friendly error", async ({ page: anon }) => {
  await anon.goto("/login");
  await anon.getByLabel("Email").fill(ADMIN.email);
  await anon.getByLabel("Password").fill("not the password");
  await anon.getByRole("button", { name: "Sign in" }).click();
  // Matched by text: Next.js's own route announcer also has role="alert".
  await expect(anon.getByText("That email and password don't match. Please try again.")).toBeVisible();
  await expect(anon).toHaveURL(/\/login$/);
});
