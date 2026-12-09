import { render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ExampleRow } from "@/components/review/example-row";
import { I18nProvider } from "@/lib/i18n";
import type { ExampleOut } from "@/lib/builds-types";
import { EXAMPLES } from "../fixtures/builds";

const noop = vi.fn();

function renderRow(example: ExampleOut, lang: "en" | "km" = "en") {
  return render(
    <I18nProvider lang={lang}>
      <table><tbody>
        <ExampleRow example={example} n={4} active={false} editing={false} moreCost={0.01}
          onActivate={noop} onEdit={noop} onCancel={noop} onSave={noop} onRate={noop} onToggleTest={noop} onDelete={noop} onMore={noop} />
      </tbody></table>
    </I18nProvider>,
  );
}

describe("review row", () => {
  it("issue chips show plain words", () => {
    renderRow({ ...EXAMPLES[3], issues: ["duplicate", "not_in_source", "too_short", "too_long", "personal_info"] });
    const row = screen.getByRole("row");
    for (const words of ["Maybe a repeat", "Not found in your files", "Very short", "Very long", "Might contain personal details"]) {
      expect(within(row).getByText(words)).toBeInTheDocument();
    }
    expect(row).not.toHaveTextContent(/duplicate|not_in_source|too_short|too_long|personal_info/);
  });

  it("names the turns in plain words, never user or assistant", () => {
    renderRow(EXAMPLES[0]);
    const row = screen.getByRole("row");
    expect(within(row).getByText("Customer")).toBeInTheDocument();
    expect(within(row).getByText("Your AI")).toBeInTheDocument();
    expect(row).not.toHaveTextContent(/\buser\b|\bassistant\b/i);
    expect(within(row).getByText(EXAMPLES[0].messages[1].content)).toBeInTheDocument();
  });

  it("shows no Khmer in English mode", () => {
    renderRow(EXAMPLES[2]);
    expect(document.body.textContent).not.toMatch(/[ក-៿]/);
  });
});
