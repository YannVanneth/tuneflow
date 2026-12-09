import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { GoalPicker } from "@/components/projects/goal-picker";
import { I18nProvider } from "@/lib/i18n";
import { TEMPLATES } from "../fixtures/workflows";

const JARGON = /\b(LoRA|QLoRA|epochs?|learning rate|tokens?|quant|SFT|DPO)\b/i;

describe("projects goal picker", () => {
  it("goal picker shows five plain cards", () => {
    const onChange = vi.fn();
    render(<GoalPicker templates={TEMPLATES} value={null} onChange={onChange} />);
    const cards = screen.getAllByRole("radio");
    expect(cards).toHaveLength(5);
    for (const tpl of TEMPLATES) {
      const card = screen.getByRole("radio", { name: new RegExp(tpl.label.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")) });
      expect(card).toHaveTextContent(tpl.hint);
      expect(card.querySelector("svg")).not.toBeNull();
    }
    expect(document.body.textContent).not.toMatch(JARGON);
    expect(document.body.textContent).not.toMatch(/[ក-៿]/);
    fireEvent.click(screen.getByRole("radio", { name: /Customer support/ }));
    expect(onChange).toHaveBeenCalledWith(TEMPLATES.find((x) => x.id === "support_bot"));
  });

  it("the chosen card is checked", () => {
    render(<GoalPicker templates={TEMPLATES} value="brand_voice" onChange={() => {}} />);
    expect(screen.getByRole("radio", { name: /brand's style/ })).toHaveAttribute("aria-checked", "true");
    expect(screen.getByRole("radio", { name: /Customer support/ })).toHaveAttribute("aria-checked", "false");
  });

  it("Khmer mode keeps working", () => {
    render(<I18nProvider lang="km"><GoalPicker templates={TEMPLATES} value={null} onChange={() => {}} /></I18nProvider>);
    expect(screen.getAllByRole("radio")).toHaveLength(5);
  });
});
