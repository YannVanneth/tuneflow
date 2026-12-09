import { expect, test, type Page } from "@playwright/test";
import type { NewWorkflow, StartRequest, WorkflowUpdate } from "@/lib/workflow-types";
import { RUN_TRAINING } from "../fixtures/runs";
import { CHECK_OK, CHECK_PROBLEMS, NODE_TYPES, TEMPLATES, WORKFLOW, WORKFLOWS } from "../fixtures/workflows";
import { ADMIN, signIn } from "./helpers";

// Runs after setup.spec. Every projects route is mocked with the shared fixtures; nothing rents a GPU.
async function mockProject(page: Page, check: () => object = () => CHECK_OK) {
  const saved: WorkflowUpdate[] = [];
  let started: StartRequest | null = null;
  await page.route("**/api/node-types", (r) => r.fulfill({ json: NODE_TYPES }));
  await page.route(`**/api/workflows/${WORKFLOW.id}`, (r) => {
    if (r.request().method() === "PUT") {
      const body = r.request().postDataJSON() as WorkflowUpdate;
      saved.push(body);
      return r.fulfill({ json: { ...WORKFLOW, ...body } });
    }
    return r.fulfill({ json: WORKFLOW });
  });
  await page.route(`**/api/workflows/${WORKFLOW.id}/check`, (r) => r.fulfill({ json: check() }));
  await page.route(`**/api/workflows/${WORKFLOW.id}/start`, (r) => {
    started = r.request().postDataJSON() as StartRequest;
    return r.fulfill({ json: RUN_TRAINING });
  });
  await page.route(`**/api/runs/${RUN_TRAINING.id}`, (r) => r.fulfill({ json: RUN_TRAINING }));
  await page.route(`**/api/runs/${RUN_TRAINING.id}/events*`, (r) => r.fulfill({ json: [] }));
  return { saved, started: () => started };
}

test("pick a goal, see the canvas, see the price, start, land on the run page", async ({ page }) => {
  let created: NewWorkflow | null = null;
  await page.route("**/api/templates", (r) => r.fulfill({ json: TEMPLATES }));
  await page.route("**/api/workflows", (r) => {
    if (r.request().method() !== "POST") return r.fulfill({ json: WORKFLOWS });
    created = r.request().postDataJSON() as NewWorkflow;
    return r.fulfill({ json: WORKFLOW });
  });
  const project = await mockProject(page);

  await signIn(page, ADMIN);
  await page.getByRole("link", { name: /^(New project|Start your first project)$/ }).click();
  await expect(page).toHaveURL(/\/projects\/new$/);
  await expect(page.getByRole("heading", { level: 1, name: "What do you want your AI to do?" })).toBeVisible();
  await expect(page.getByRole("radio")).toHaveCount(5);

  await page.getByRole("radio", { name: /Customer support/ }).click();
  await expect(page.getByLabel("Project name")).toHaveValue("Customer support");
  await page.getByLabel("Project name").fill("Support helper");
  await page.getByRole("button", { name: "Create project" }).click();

  await expect(page).toHaveURL(new RegExp(`/projects/${WORKFLOW.id}$`));
  expect(created).toEqual({ name: "Support helper", template_id: "support_bot" });
  await expect(page.getByRole("group", { name: "Project canvas" })).toContainText("Your training data");
  const bar = page.getByTestId("cost-bar");
  await expect(bar).toContainText("Estimated cost: $0.80 · about 45 min · Your remaining budget: $18.20");
  await bar.getByRole("button", { name: "Show details" }).click();
  await expect(bar).toContainText("Using the Small & cheap brain");

  // Renaming saves by itself.
  await page.getByLabel("Project name").fill("Support helper v2");
  await expect(page.getByText("Saved")).toBeVisible();
  await expect.poll(() => project.saved.at(-1)?.name).toBe("Support helper v2");

  await page.getByRole("button", { name: "Start training (at most $1.10)" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText("$0.80 · about 45 min");
  await expect(dialog).toContainText("Make it run on my computer");
  await dialog.getByRole("button", { name: "Yes, start (at most $1.10)" }).click();

  await expect(page).toHaveURL(new RegExp(`/runs/${RUN_TRAINING.id}$`));
  expect(project.started()).toEqual({ seen_usd_high: 1.1 });
});

test("problems keep Start off and a failed check offers a retry", async ({ page }) => {
  let answer: () => object = () => CHECK_PROBLEMS;
  await mockProject(page, () => answer());
  await page.route(`**/api/workflows/${WORKFLOW.id}/check`, (r) => {
    const a = answer();
    return "status" in a ? r.fulfill({ status: 500, json: { detail: "boom" } }) : r.fulfill({ json: a });
  });
  await signIn(page, ADMIN);
  await page.goto(`/projects/${WORKFLOW.id}`);

  const bar = page.getByTestId("cost-bar");
  await expect(bar.getByRole("button", { name: "Fix 3 things before starting" })).toBeVisible();
  await expect(bar.getByRole("button", { name: /Start training/ })).toBeDisabled();
  // "Fix 3 things" opens the step with the first problem.
  await bar.getByRole("button", { name: "Fix 3 things before starting" }).click();
  const settings = page.getByRole("region", { name: "Step settings" });
  await expect(settings.getByRole("heading", { level: 2 })).toHaveText("Your training data");

  answer = () => ({ status: 500 });
  await page.getByLabel("Project name").fill("Still editable");
  await page.reload();
  await expect(bar).toContainText("Couldn't check the price right now");
  await expect(bar.getByRole("button", { name: /Start training/ })).toBeDisabled();

  answer = () => CHECK_OK;
  await bar.getByRole("button", { name: "Retry" }).click();
  await expect(bar.getByRole("button", { name: "Start training (at most $1.10)" })).toBeEnabled();
});

test("the projects list shows each project and deletes after asking", async ({ page }) => {
  let list = [...WORKFLOWS];
  await page.route("**/api/workflows", (r) => r.fulfill({ json: list }));
  await page.route("**/api/workflows/wf_2b77", (r) => {
    if (r.request().method() === "DELETE") { list = list.filter((w) => w.id !== "wf_2b77"); return r.fulfill({ status: 204 }); }
    return r.fulfill({ json: WORKFLOW });
  });
  await signIn(page, ADMIN);
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Projects" }).click();
  await expect(page).toHaveURL(/\/projects$/);
  await expect(page.getByRole("link", { name: "Support helper" })).toBeVisible();
  await expect(page.getByText("2 trainings")).toBeVisible();
  await expect(page.getByRole("link", { name: "Last training" })).toHaveAttribute("href", "/runs/run_7f3a");

  await page.getByRole("button", { name: "Delete Shop FAQ" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Delete project" }).click();
  await expect(page.getByRole("link", { name: "Shop FAQ" })).toHaveCount(0);

  list = [];
  await page.reload();
  await expect(page.getByText("No projects yet")).toBeVisible();
  await page.getByRole("link", { name: "New project" }).click();
  await expect(page).toHaveURL(/\/projects\/new$/);
});
