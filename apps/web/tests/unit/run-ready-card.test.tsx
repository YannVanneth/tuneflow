import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ReadyCard } from "@/components/runs/run-view";
import { I18nProvider } from "@/lib/i18n";
import { RUN_READY } from "../fixtures/runs";

describe("ready card", () => {
  it("shows only results people can open: no tile for a file left on the rented computer", () => {
    const run = { ...RUN_READY, artifacts: [
      { kind: "gguf", uri: "/workspace/out/model.gguf", size_bytes: 2_000_000_000, meta: {} },
      { kind: "compare", uri: "file:///work/compare.json", size_bytes: 8_200, meta: {} },
    ] };
    render(<ReadyCard run={run} />);
    expect(screen.getByRole("link", { name: /Saved to Hugging Face/ })).toHaveAttribute("href", "https://huggingface.co/my-team/support-bot");
    expect(screen.queryByText("File for your own computer")).toBeNull();
    expect(screen.queryByText(/workspace/)).toBeNull();
    expect(screen.queryByText("Compare answers")).toBeNull();
  });

  it("a downloadable file is a link", () => {
    render(<ReadyCard run={RUN_READY} />);
    expect(screen.getByRole("link", { name: /File for your own computer/ })).toHaveAttribute("href", "https://huggingface.co/my-team/support-bot");
  });
});
