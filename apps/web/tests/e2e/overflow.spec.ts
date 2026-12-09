import { expect, type Page, test } from "@playwright/test";
import type { BuildOut } from "@/lib/builds-types";
import type { RunSummary } from "@/lib/runs-types";
import type { User } from "@/lib/types";
import type { WorkflowSummary } from "@/lib/workflow-types";
import { BUILD_DRAFT, BUILD_REVIEWING, EXAMPLES } from "../fixtures/builds";
import { RUN_LIST } from "../fixtures/runs";
import { WORKFLOWS } from "../fixtures/workflows";
import { ADMIN, signIn } from "./helpers";

// Runs after setup.spec. Lists full of long, unbroken names and emails (mocked, so nothing is created) must never
// make the page scroll sideways, on a phone (390px) or a wide screen (1440px).
test.describe.configure({ mode: "serial" });

const LONG = "Supercalifragilistic".repeat(8); // 160 characters, no spaces
const EMAIL = `${"someone.with.a.very.long.name".repeat(3)}@an-extremely-long-company-domain-name.example`;

const runs: RunSummary[] = Array.from({ length: 30 }, (_, i) => ({
  ...RUN_LIST[i % RUN_LIST.length], id: `run_long_${i}`, name: `${LONG}${i}`, owner_name: LONG,
}));
const projects: WorkflowSummary[] = Array.from({ length: 12 }, (_, i) => ({
  ...WORKFLOWS[i % WORKFLOWS.length], id: `wf_long_${i}`, name: `${LONG}${i}`, owner_name: LONG,
}));
const builds: BuildOut[] = Array.from({ length: 12 }, (_, i) => ({
  ...BUILD_DRAFT, id: `bld_long_${i}`, name: `${LONG}${i}`,
  sources: Array.from({ length: 40 }, (_, j) => ({ ...BUILD_DRAFT.sources[0], id: `src_${i}_${j}`, name: `${LONG}.pdf` })),
}));
const users: User[] = Array.from({ length: 15 }, (_, i) => ({
  id: 100 + i, name: `${LONG}${i}`, email: `${i}${EMAIL}`, role: i % 3 ? "member" : "admin", monthly_budget_usd: 12345.67, language: "en",
}));

const review: BuildOut = { ...BUILD_REVIEWING, id: "bld_long_review", name: LONG, sources: builds[0].sources };
const longExamples = EXAMPLES.map((e) => ({
  ...e, source_name: `${LONG}.pdf`, messages: e.messages.map((m) => ({ ...m, content: `${m.content} ${LONG}` })),
}));

async function seed(page: Page) {
  await page.route(`**/api/builds/${review.id}`, (r) => r.fulfill({ json: review }));
  await page.route(`**/api/builds/${review.id}/examples*`, (r) => r.fulfill({ json: { items: longExamples, total: 588 } }));
  await page.route(/\/api\/runs(\?.*)?$/, (r) => r.fulfill({ json: runs }));
  await page.route(/\/api\/workflows$/, (r) => r.fulfill({ json: projects }));
  await page.route(/\/api\/builds$/, (r) => r.fulfill({ json: builds }));
  await page.route(/\/api\/users$/, (r) => r.fulfill({ json: users }));
}

async function noSidewaysScroll(page: Page, path: string) {
  await page.goto(path);
  await expect(page.locator("main h1, h1").first()).toBeVisible();
  await page.waitForLoadState("networkidle");
  const { scroll, inner } = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, inner: window.innerWidth }));
  expect(scroll, `${path} is ${scroll}px wide in a ${inner}px window`).toBeLessThanOrEqual(inner);
}

for (const width of [390, 1440]) {
  test(`no sideways scrolling with long names at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await seed(page);
    await signIn(page, ADMIN);
    for (const path of ["/runs", "/projects", "/data", "/admin/team", `/data/${review.id}`, `/data/${review.id}/review`]) {
      await noSidewaysScroll(page, path);
    }
  });
}
