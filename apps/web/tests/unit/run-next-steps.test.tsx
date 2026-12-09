// The run page leads back to the project: a failed run's main button, and "What next" once it's ready.
import { act, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { I18nProvider } from "@/lib/i18n";
import type { RunDetail } from "@/lib/runs-types";
import { SessionCtx } from "@/lib/session";
import { EVENTS, RUN_FAILED, RUN_READY } from "../fixtures/runs";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), replace: vi.fn() }) }));
vi.mock("next/link", () => ({
  default: ({ children, href, ...rest }: { children: React.ReactNode; href: string }) => <a href={href} {...rest}>{children}</a>,
}));
import { RunView } from "@/components/runs/run-view";

const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
function serve(run: RunDetail) {
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    if (url === "/api/runs/limits") return json({ run_max_spend_usd: 5, remaining_budget_usd: 20, demo_gpu: false });
    if (url.includes("/events")) return json(EVENTS);
    return json(run);
  }));
}
const session = {
  user: { id: 1, email: "a@example.com", name: "Sokha", role: "member" as const, monthly_budget_usd: 20, language: "en" as const },
  signOut: async () => {},
};
async function show(run: RunDetail, lang: "en" | "km" = "en") {
  serve(run);
  render(<I18nProvider lang={lang}><SessionCtx.Provider value={session}><RunView id={run.id} /></SessionCtx.Provider></I18nProvider>);
  await act(async () => { await new Promise((r) => setTimeout(r, 0)); });
}
const hrefs = () => screen.getAllByRole("link").map((a) => a.getAttribute("href"));

describe("run page next steps", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("goes back to all trainings", async () => {
    await show(RUN_READY);
    expect(screen.getByRole("link", { name: /All trainings/ })).toHaveAttribute("href", "/runs");
  });

  it("a failed run from a project offers to open that project", async () => {
    await show({ ...RUN_FAILED, project_id: "wf_9c1e", project_name: "Support helper" });
    expect(screen.getByRole("link", { name: /Open the project to try again/ })).toHaveAttribute("href", "/projects/wf_9c1e");
    expect(hrefs()).not.toContain("/runs/new");
  });

  it("a failed run from the simple form offers a new project", async () => {
    await show({ ...RUN_FAILED, project_id: null, project_name: null });
    expect(screen.getByRole("link", { name: /Start a new project/ })).toHaveAttribute("href", "/projects/new");
    expect(hrefs()).not.toContain("/runs/new");
  });

  it("a finished run says what next: where it was saved, compare answers, and train again", async () => {
    await show({ ...RUN_READY, project_id: "wf_9c1e", project_name: "Support helper" });
    const next = screen.getByRole("region", { name: "What next" });
    expect(within(next).getByRole("link", { name: /Compare answers/ })).toHaveAttribute("href", `/runs/${RUN_READY.id}/compare`);
    expect(within(next).getByRole("link", { name: /Train again/ })).toHaveAttribute("href", "/projects/wf_9c1e");
    expect(within(next).getByRole("link", { name: /my-team\/support-bot/ }))
      .toHaveAttribute("href", "https://huggingface.co/my-team/support-bot");
    expect(within(next).queryByText(/Coming soon/)).toBeNull();
  });

  it("a failed run does not show Compare answers or Run it on my computer", async () => {
    await show({ ...RUN_FAILED, project_id: "wf_9c1e", project_name: "Support helper" });
    expect(screen.queryByRole("link", { name: /Compare answers/ })).toBeNull();
    expect(screen.queryByRole("region", { name: "Run it on my computer" })).toBeNull();
  });

  it("a finished run without a project starts a new one to train again", async () => {
    await show({ ...RUN_READY, project_id: null, project_name: null });
    const next = screen.getByRole("region", { name: "What next" });
    expect(within(next).getByRole("link", { name: /Compare answers/ })).toHaveAttribute("href", `/runs/${RUN_READY.id}/compare`);
    expect(within(next).getByRole("link", { name: /Train again/ })).toHaveAttribute("href", "/projects/new");
  });

  it("the failure heading is translated in Khmer", async () => {
    await show({ ...RUN_FAILED, project_id: null }, "km");
    expect(screen.queryByText("The GPU ran out of memory")).toBeNull();
  });

  it("hides Run it on my computer when no downloadable GGUF file was saved", async () => {
    await show({
      ...RUN_READY,
      artifacts: [{ kind: "gguf", uri: "/workspace/out/model-q4_k_m.gguf", size_bytes: 2_000_000_000, meta: {} }],
    });
    expect(screen.queryByRole("region", { name: "Run it on my computer" })).toBeNull();
  });

  it("shows Run it on my computer for a Hugging Face file with Ollama and LM Studio steps and no GGUF jargon", async () => {
    await show(RUN_READY);
    const card = screen.getByRole("region", { name: "Run it on my computer" });
    expect(within(card).getByRole("link", { name: /my-team\/support-bot/ }))
      .toHaveAttribute("href", "https://huggingface.co/my-team/support-bot");
    expect(card.textContent).toContain("ollama create");
    expect(card.textContent).toContain("ollama run");
    expect(card.textContent).toContain("LM Studio");
    expect(card.textContent).not.toMatch(/\bGGUF\b/i);
  });

  it("shows Run it on my computer for a Google Drive file", async () => {
    await show({
      ...RUN_READY,
      hf_repo: null,
      artifacts: [
        {
          kind: "gguf",
          uri: "https://drive.google.com/drive/folders/folder123",
          size_bytes: 2_100_000_000,
          meta: { output: "gdrive(root)", quant: "q4_k_m" },
        },
      ],
    });
    const card = screen.getByRole("region", { name: "Run it on my computer" });
    expect(within(card).getByRole("link", { name: /Google Drive/i }))
      .toHaveAttribute("href", "https://drive.google.com/drive/folders/folder123");
    expect(card.textContent).toContain("ollama create");
    expect(card.textContent).toContain("LM Studio");
  });

  it("shows the recorded Modelfile text when the run saved one", async () => {
    const modelfileText = 'FROM ./model-q4_k_m.gguf\n\nPARAMETER stop "<|eot_id|>"\n';
    await show({
      ...RUN_READY,
      artifacts: [
        ...RUN_READY.artifacts,
        {
          kind: "modelfile",
          uri: "https://huggingface.co/my-team/support-bot",
          size_bytes: modelfileText.length,
          meta: { content: modelfileText },
        },
      ],
    });
    const card = screen.getByRole("region", { name: "Run it on my computer" });
    expect(card.textContent).toContain('PARAMETER stop "<|eot_id|>"');
    expect(card.textContent).toContain("ollama create");
  });
});
