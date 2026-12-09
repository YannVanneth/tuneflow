import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { SessionCtx } from "@/lib/session";
import type { User } from "@/lib/types";
import { DATASET, ESTIMATE, MODELS } from "../fixtures/runs";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push, replace: push }) }));
vi.mock("@/components/new-run/upload", () => ({
  uploadDataset: vi.fn(async (_file: File, onProgress: (p: number) => void) => { onProgress(1); return DATASET; }),
}));

import { NewRunForm } from "@/components/new-run/new-run-form";

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

let hfConnected = true;
beforeEach(() => {
  hfConnected = true;
  localStorage.clear();
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    if (url === "/api/models") return json(MODELS);
    if (url === "/api/runs/estimate") return json(ESTIMATE);
    if (url === "/api/settings/status") return json({ vast: true, llm: true, huggingface: hfConnected, google: false, defaults: true, public_url: true });
    return json({ detail: "not mocked" }, 404);
  }));
});
afterEach(() => vi.unstubAllGlobals());

const user = (role: "admin" | "member") => ({ id: "u1", name: "Sokha", email: "s@example.com", role }) as unknown as User;
function renderAs(role: "admin" | "member") {
  return render(<SessionCtx.Provider value={{ user: user(role), signOut: async () => {} }}><NewRunForm /></SessionCtx.Provider>);
}
async function addFile() {
  await screen.findByText("Small & cheap");
  const file = new File(['{"messages":[]}\n'], "support-faq.jsonl", { type: "application/jsonl" });
  fireEvent.change(screen.getByLabelText("Choose a file"), { target: { files: [file] } });
  await screen.findByText("640 conversations, ready");
}

describe("new-run saving is required", () => {
  it("Start stays disabled with a plain hint until a Hugging Face repo is written", async () => {
    renderAs("member");
    await addFile();
    expect(screen.getByRole("heading", { name: "Where to save your trained AI" })).toBeInTheDocument();
    expect(screen.queryByText(/Leave empty/)).toBeNull();
    const start = screen.getByRole("button", { name: /Start training/ });
    await waitFor(() => expect(screen.getByTestId("cost-bar")).toHaveTextContent("Write where to save your trained AI, for example my-team/support-bot."));
    expect(start).toBeDisabled();

    fireEvent.change(screen.getByLabelText(/Hugging Face repo/), { target: { value: "my-team/support-bot" } });
    await waitFor(() => expect(screen.getByRole("button", { name: "Start training ($0.32)" })).toBeEnabled(), { timeout: 3000 });
  });

  it("suggests owner/name from the last owner used and the training name, with no API call", async () => {
    localStorage.setItem("tf:hf-owner", "my-team");
    renderAs("member");
    await addFile();
    expect(screen.getByLabelText(/Hugging Face repo/)).toHaveValue("my-team/support-faq");
    const calls = (fetch as unknown as ReturnType<typeof vi.fn>).mock.calls.map(([u]) => String(u));
    expect(calls.filter((u) => u.includes("huggingface"))).toEqual([]);
  });

  it("when Hugging Face isn't connected, members see a calm card and Start stays disabled", async () => {
    hfConnected = false;
    renderAs("member");
    await addFile();
    expect(await screen.findByText("Saving is not set up yet. Ask your admin to connect Hugging Face in Settings.")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Open settings/ })).toBeNull();
    await new Promise((r) => setTimeout(r, 600));
    expect(screen.getByRole("button", { name: /Start training/ })).toBeDisabled();
  });

  it("admins get a link to Settings on the not-set-up card", async () => {
    hfConnected = false;
    renderAs("admin");
    await screen.findByText("Saving is not set up yet. Ask your admin to connect Hugging Face in Settings.");
    expect(screen.getByRole("link", { name: /Open settings/ })).toHaveAttribute("href", "/admin/settings");
  });
});
