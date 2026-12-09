import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { SourceList } from "@/components/builds/source-list";
import { fileProblem } from "@/components/builds/format";
import { BUILD_DRAFT } from "../fixtures/builds";

describe("builds sources", () => {
  it("failed file shows plain message and can be removed", () => {
    const onRemove = vi.fn();
    render(<SourceList sources={BUILD_DRAFT.sources} uploads={[]} onRemove={onRemove} />);
    const failed = screen.getByRole("listitem", { name: "scan.pdf" });
    expect(failed).toHaveTextContent("This PDF looks like scanned pictures of pages, so its text can't be read yet. Try a PDF with real text.");
    fireEvent.click(within(failed).getByRole("button", { name: "Remove scan.pdf" }));
    expect(onRemove).toHaveBeenCalledWith("src_3");

    expect(screen.getByRole("listitem", { name: "handbook.pdf" })).toHaveTextContent("Ready · 42 pages");
    expect(screen.getByRole("listitem", { name: "returns.docx" })).toHaveTextContent("Ready");
    expect(screen.getByRole("listitem", { name: "https://example.com/faq" })).toHaveTextContent("Reading…");
  });

  it("files still uploading show their progress", () => {
    render(<SourceList sources={[]} uploads={[{ key: "u1", name: "notes.txt", progress: 0.5, error: null }]} onRemove={() => {}} />);
    expect(screen.getByRole("listitem", { name: "notes.txt" })).toHaveTextContent("Uploading… 50%");
  });

  it("refuses unsupported and oversized files before uploading, in plain words", () => {
    expect(fileProblem({ name: "photo.jpg", size: 10 })).toMatch(/can't be read/);
    expect(fileProblem({ name: "big.pdf", size: 51 * 1024 * 1024 })).toMatch(/up to 50 MB/);
    expect(fileProblem({ name: "Report.PDF", size: 1000 })).toBeNull();
  });
});
