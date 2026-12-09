import { expect, test, type Page } from "@playwright/test";
import type { AssistantReply, DraftReply, Graph, NewWorkflow, StartRequest, WorkflowUpdate } from "@/lib/workflow-types";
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
  await expect(bar).toContainText("about $0.80 · 45 min · $18.20 left");
  await bar.getByRole("button", { name: /about \$0\.80/ }).click();
  await expect(page.getByRole("dialog", { name: "Price details" })).toContainText("Using the Small & cheap brain");
  await page.keyboard.press("Escape");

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

test("the canvas works like a node editor: +, step details, tidy up", async ({ page }) => {
  const project = await mockProject(page);
  await page.route("**/api/datasets", (r) => r.fulfill({ json: [] }));
  await signIn(page, ADMIN);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(`/projects/${WORKFLOW.id}`);
  const canvas = page.getByRole("group", { name: "Project canvas" });
  await expect(canvas.getByRole("button", { name: "Make it run on my computer", exact: true })).toBeVisible();
  // The page itself never scrolls: the canvas fills the window.
  expect(await page.evaluate(() => document.scrollingElement!.scrollHeight <= innerHeight + 1)).toBe(true);

  // "+" after the last step opens "Add a step" on the right; picking one adds it after that step.
  await canvas.getByRole("button", { name: "Add a step after Make it run on my computer" }).click();
  const creator = page.getByRole("dialog", { name: "Add a step" });
  await creator.getByRole("searchbox", { name: "Search steps" }).fill("hugging");
  await creator.getByRole("button", { name: /Save to Hugging Face/ }).click();
  await expect(canvas.getByRole("button", { name: "Save to Hugging Face", exact: true })).toBeVisible();
  await expect.poll(() => project.saved.at(-1)?.graph?.edges.some((e) => e.source === "n6" && e.target === "n7")).toBe(true);

  // Double-click opens the step's details over the canvas; Escape goes back.
  await canvas.getByRole("button", { name: "Teach", exact: true }).dblclick();
  const settings = page.getByRole("region", { name: "Step settings" });
  await expect(settings.getByRole("heading", { level: 2 })).toHaveText("Teach");
  await expect(settings.getByRole("region", { name: "What goes in" })).toContainText("Choose a brain");
  await page.keyboard.press("Escape");
  await expect(settings).toHaveCount(0);

  await page.getByRole("button", { name: "Tidy up" }).click();
  await expect.poll(() => {
    const g = project.saved.at(-1)?.graph as Graph | undefined;
    const x = (type: string) => g?.nodes.find((n) => n.type === type)?.position.x ?? -1;
    return x("data") < x("brain") && x("brain") < x("teach");
  }).toBe(true);
});

test("the AI helper proposes changes; Apply puts them on the canvas and Undo takes them off", async ({ page }) => {
  const project = await mockProject(page);
  const after: Graph = {
    nodes: [...WORKFLOW.graph.nodes, { id: "n7", type: "save_hf", position: { x: 1620, y: 120 }, config: {} }],
    edges: [...WORKFLOW.graph.edges, { id: "en6-n7", source: "n6", target: "n7" }],
  };
  const reply: AssistantReply = {
    reply: "I added a step that saves your AI to Hugging Face.",
    ops: [{ op: "add_step", type: "save_hf", after: "n6", config: {} }], graph_after: after, problems: [], cost_usd: 0.001,
  };
  await page.route(`**/api/workflows/${WORKFLOW.id}/assistant`, (r) => r.fulfill({ json: reply }));
  await signIn(page, ADMIN);
  await page.goto(`/projects/${WORKFLOW.id}`);
  await page.getByRole("button", { name: "Ask AI" }).click();
  const helper = page.getByRole("complementary", { name: "AI helper" });
  await helper.getByRole("button", { name: "Save it to Hugging Face" }).click();
  await expect(helper.getByRole("region", { name: "Proposed changes" })).toContainText("Add: Save to Hugging Face");
  await expect(helper).toContainText("$0.001");
  const canvas = page.getByRole("group", { name: "Project canvas" });
  await expect(canvas.locator('[data-preview="added"]')).toBeVisible();
  await helper.getByRole("button", { name: "Apply" }).click();
  await expect(canvas.locator("[data-preview]")).toHaveCount(0);
  await expect.poll(() => project.saved.at(-1)?.graph?.nodes.length).toBe(after.nodes.length);
  await page.getByRole("button", { name: "Undo" }).click();
  await expect(canvas.getByRole("button", { name: "Save to Hugging Face", exact: true })).toHaveCount(0);
  await expect.poll(() => project.saved.at(-1)?.graph?.nodes.length).toBe(WORKFLOW.graph.nodes.length);
});

test("describe a project in your own words and create it", async ({ page }) => {
  const draft: DraftReply = {
    reply: "A helper that answers questions about your shop.", template_id: "answer_questions", name: "Shop answers",
    graph: TEMPLATES[0].graph, cost_usd: 0.002,
  };
  let created: NewWorkflow | null = null;
  await page.route("**/api/templates", (r) => r.fulfill({ json: TEMPLATES }));
  await page.route("**/api/workflows/draft", (r) => r.fulfill({ json: draft }));
  await page.route("**/api/workflows", (r) => {
    if (r.request().method() !== "POST") return r.fulfill({ json: WORKFLOWS });
    created = r.request().postDataJSON() as NewWorkflow;
    return r.fulfill({ json: WORKFLOW });
  });
  const project = await mockProject(page);
  await signIn(page, ADMIN);
  await page.goto("/projects/new");
  await page.getByRole("textbox", { name: "Describe it in your own words" }).fill("Answer questions about my shop");
  await page.getByRole("button", { name: "Draft my project" }).click();
  await expect(page.getByText(draft.reply)).toBeVisible();
  await page.getByRole("button", { name: "Create this project" }).click();
  await expect(page).toHaveURL(new RegExp(`/projects/${WORKFLOW.id}$`));
  expect(created).toEqual({ name: "Shop answers", template_id: "answer_questions" });
  await expect.poll(() => project.saved[0]?.graph).toEqual(draft.graph);
});
