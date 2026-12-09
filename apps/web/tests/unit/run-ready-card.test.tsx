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

  it("names the parts that could not be made, calmly, and nothing when all worked", () => {
    const { unmount } = render(<ReadyCard run={{ ...RUN_READY, skipped: ["export_gguf", "evaluate", "compare"] }} />);
    const note = screen.getByRole("note");
    expect(note).toHaveTextContent("Your AI was saved, but the file for running it on your own computer could not be made.");
    expect(note).toHaveTextContent("The quality check could not run.");
    expect(note).toHaveTextContent("The before/after answers could not be made.");
    unmount();
    const merge = render(<ReadyCard run={{ ...RUN_READY, skipped: ["merge"] }} />);
    expect(screen.getByRole("note")).toHaveTextContent("Your AI was saved, but the file for running it on your own computer could not be made.");
    merge.unmount();
    render(<ReadyCard run={RUN_READY} />);
    expect(screen.queryByRole("note")).toBeNull();
  });

  it("translates the notes in Khmer mode", () => {
    render(<I18nProvider lang="km"><ReadyCard run={{ ...RUN_READY, skipped: ["export_gguf", "evaluate", "compare"] }} /></I18nProvider>);
    expect(screen.getByRole("note").textContent).not.toMatch(/[A-Za-z]{4,}/);
  });
});
