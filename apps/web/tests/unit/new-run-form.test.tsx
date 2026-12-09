import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { DATASET, ESTIMATE, MODELS } from "../fixtures/runs";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push, replace: push }) }));
vi.mock("@/components/new-run/upload", () => ({
  uploadDataset: vi.fn(async (_file: File, onProgress: (p: number) => void) => { onProgress(1); return DATASET; }),
}));

import { NewRunForm } from "@/components/new-run/new-run-form";

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

beforeEach(() => {
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    if (url === "/api/models") return json(MODELS);
    if (url === "/api/runs/estimate") return json(ESTIMATE);
    return json({ detail: "not mocked" }, 404);
  }));
});
afterEach(() => vi.unstubAllGlobals());

describe("new-run form", () => {
  it("start button disabled until file ready", async () => {
    render(<NewRunForm />);
    await screen.findByText("Small & cheap");
    expect(screen.getByRole("button", { name: /Start training/ })).toBeDisabled();
    expect(screen.getByTestId("cost-bar")).toHaveTextContent("Add your training file to see the price.");

    const file = new File(['{"messages":[]}\n'], "support-faq.jsonl", { type: "application/jsonl" });
    fireEvent.change(screen.getByLabelText("Choose a file"), { target: { files: [file] } });

    expect(await screen.findByText("640 conversations, ready")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/Hugging Face repo/), { target: { value: "my-team/support-bot" } });
    await waitFor(() => expect(screen.getByRole("button", { name: "Start training ($0.32)" })).toBeEnabled(), { timeout: 3000 });
  });

  it("a file that isn't .jsonl gets a plain message", async () => {
    render(<NewRunForm />);
    await screen.findByText("Small & cheap");
    const file = new File(["a,b"], "data.csv", { type: "text/csv" });
    fireEvent.change(screen.getByLabelText("Choose a file"), { target: { files: [file] } });
    expect(await screen.findByText(/Please choose a \.jsonl training file/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Start training/ })).toBeDisabled();
  });
});
