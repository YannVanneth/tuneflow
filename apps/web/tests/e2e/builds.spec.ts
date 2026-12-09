import { expect, test } from "@playwright/test";
import type { BuildOut, GenerateRequest, SourceOut } from "@/lib/builds-types";
import { BUILD_DRAFT, BUILD_GENERATING, BUILD_REVIEWING, ESTIMATE } from "../fixtures/builds";
import { ADMIN, signIn } from "./helpers";

// Runs after setup.spec. Every M4 API route is mocked with the shared fixtures; no AI is called and nothing is spent.
test("create, add files, see price, make examples, see progress", async ({ page }) => {
  const id = BUILD_DRAFT.id;
  const READ: Record<string, SourceOut> = Object.fromEntries(BUILD_DRAFT.sources.map((s) => [s.name, s]));
  let build: BuildOut = { ...BUILD_DRAFT, status: "draft", sources: [] };
  const seen = new Set<string>(); // sources already shown once as "Reading…"
  let created: { name: string; goal: string } | null = null;
  let generate: GenerateRequest | null = null;
  const targets: (string | null)[] = [];
  let polls = 0;

  await page.route(/\/api\/builds(\/|\?|$)/, async (route) => {
    const req = route.request();
    const url = new URL(req.url());
    const path = url.pathname;
    const method = req.method();
    if (path === "/api/builds" && method === "POST") {
      created = req.postDataJSON();
      return route.fulfill({ json: build });
    }
    if (path === "/api/builds") return route.fulfill({ json: [] });
    if (path === `/api/builds/${id}/sources` && method === "POST") {
      const name = /filename="([^"]+)"/.exec(req.postData() ?? "")?.[1] ?? "file";
      const s: SourceOut = { ...(READ[name] ?? READ["handbook.pdf"]), name, status: "extracting", n_pages: null, error: null };
      build = { ...build, status: "extracting", sources: [...build.sources, s] };
      return route.fulfill({ json: [s] });
    }
    if (path.startsWith(`/api/builds/${id}/sources/`) && method === "DELETE") {
      const sid = path.split("/").pop();
      build = { ...build, sources: build.sources.filter((s) => s.id !== sid) };
      return route.fulfill({ status: 204 });
    }
    if (path === `/api/builds/${id}/estimate`) {
      const target = url.searchParams.get("target");
      targets.push(target);
      const n = target ? Number(target) : ESTIMATE.n_examples;
      const usd = Math.round(ESTIMATE.usd * (n / ESTIMATE.n_examples) * 100) / 100;
      return route.fulfill({ json: { ...ESTIMATE, n_examples: n, usd, usd_high: usd * 1.4 } });
    }
    if (path === `/api/builds/${id}/generate` && method === "POST") {
      generate = req.postDataJSON();
      build = { ...BUILD_GENERATING, sources: build.sources, target_examples: generate!.target_examples, progress: 0.21 };
      return route.fulfill({ json: build });
    }
    if (path === `/api/builds/${id}`) {
      if (build.status === "generating" && ++polls >= 2) build = { ...BUILD_REVIEWING, sources: build.sources };
      // Each file is "Reading…" the first time it's asked about, then done.
      const sources = build.sources.map((s) => {
        if (s.status !== "extracting") return s;
        if (!seen.has(s.id)) { seen.add(s.id); return s; }
        return READ[s.name] ?? { ...s, status: "ready" as const };
      });
      build = { ...build, sources };
      if (build.status === "extracting" && !sources.some((s) => s.status === "extracting")) build = { ...build, status: "ready" };
      return route.fulfill({ json: build });
    }
    return route.fallback();
  });

  await signIn(page, ADMIN);

  // The new-training page points people without a training file here.
  await page.goto("/runs/new");
  await expect(page.getByRole("link", { name: /No training file\? Make one from your documents/ })).toHaveAttribute("href", "/data/new");

  // Sidebar → Your data → empty list → make examples.
  await page.getByRole("link", { name: "Your data" }).click();
  await expect(page).toHaveURL(/\/data$/);
  await expect(page.getByText("Turn your documents into training examples")).toBeVisible();
  await page.getByRole("link", { name: "Make examples from files" }).click();
  await expect(page).toHaveURL(/\/data\/new$/);

  // Pick a goal and a name.
  const next = page.getByRole("button", { name: "Next: add your files" });
  await expect(next).toBeDisabled();
  await page.getByRole("radio", { name: /Customer support/ }).click();
  await page.getByRole("textbox", { name: "Name" }).fill("Support handbook");
  await next.click();
  await expect(page).toHaveURL(new RegExp(`/data/${id}$`));
  expect(created).toEqual({ name: "Support handbook", goal: "support_bot" });
  await expect(page.getByRole("heading", { level: 1, name: "Support handbook" })).toBeVisible();
  await expect(page.getByTestId("build-price")).toContainText("Add at least one file or web page to see the price.");

  // Add several files at once; one can't be read and says why in plain words.
  await page.getByLabel("Choose files").setInputFiles([
    { name: "handbook.pdf", mimeType: "application/pdf", buffer: Buffer.from("%PDF-1.4 handbook") },
    { name: "returns.docx", mimeType: "application/vnd.openxmlformats-officedocument.wordprocessingml.document", buffer: Buffer.from("PK returns") },
    { name: "scan.pdf", mimeType: "application/pdf", buffer: Buffer.from("%PDF-1.4 scan") },
  ]);
  const files = page.getByRole("list", { name: "Your files" });
  await expect(files.getByRole("listitem", { name: "handbook.pdf" })).toContainText("Ready · 42 pages");
  await expect(files.getByRole("listitem", { name: "returns.docx" })).toContainText("Ready");
  const scan = files.getByRole("listitem", { name: "scan.pdf" });
  await expect(scan).toContainText("This PDF looks like scanned pictures of pages");
  await scan.getByRole("button", { name: "Remove scan.pdf" }).click();
  await expect(scan).toHaveCount(0);

  // The price, in dollars with the budget left, before anything is spent.
  const price = page.getByTestId("build-price");
  await expect(price).toContainText("We'll create about 600 examples from 42 pages");
  await expect(price).toContainText("about $0.35");
  await expect(price).toContainText("about 6 minutes");
  await expect(price).toContainText("Your remaining budget $18.20");

  // More examples cost more; the price follows the slider.
  await page.getByRole("slider", { name: "How many examples" }).fill("1200");
  await expect(price).toContainText("We'll create about 1,200 examples from 42 pages");
  await expect(price).toContainText("about $0.70");
  expect(targets).toContain("1200");

  // Make examples asks first; nothing starts until it's confirmed.
  await page.getByRole("button", { name: "Make examples ($0.70)" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText("Make about 1,200 examples?");
  await expect(dialog).toContainText("This costs about $0.70");
  await expect(dialog).toContainText("(at most $0.98)"); // the server's cap (usd_high), not an approximation
  expect(generate).toBeNull();
  await dialog.getByRole("button", { name: "Make examples ($0.70)" }).click();
  await expect.poll(() => generate).toEqual({ target_examples: 1200 });

  // Progress, then the result with the way to check the examples.
  await expect(page.getByTestId("build-progress")).toContainText("Writing examples… 252 of 1,200 · $0.14 so far");
  await expect(page.getByText("588 examples are ready to check")).toBeVisible({ timeout: 15_000 });
  // The next step shows in the result and again at the top of the page.
  const check = page.getByRole("link", { name: /Check your examples/ });
  await expect(check).toHaveCount(2);
  for (const link of await check.all()) await expect(link).toHaveAttribute("href", `/data/${id}/review`);
});
