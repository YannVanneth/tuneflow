import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { GoalCards } from "@/components/builds/goal-cards";
import { I18nProvider } from "@/lib/i18n";
import { GOALS } from "@/lib/builds-types";

const JARGON = /LoRA|epoch|learning rate|fine-?tun|dataset|token|prompt|LLM|JSON/i;

describe("builds goal cards", () => {
  it("goal cards show plain labels", () => {
    const onChange = vi.fn();
    render(<GoalCards value="answer_questions" onChange={onChange} />);
    const radios = screen.getAllByRole("radio");
    expect(radios).toHaveLength(4);
    for (const g of GOALS) {
      const card = screen.getByRole("radio", { name: new RegExp(g.label.replace(/[.*+?^${}()|[\]\\']/g, "\\$&")) });
      expect(card).toHaveTextContent(g.hint);
    }
    expect(screen.getByRole("radio", { name: /Answer questions/ })).toHaveAttribute("aria-checked", "true");
    expect(document.body.textContent).not.toMatch(JARGON);
    // English mode shows no Khmer at all.
    expect(document.body.textContent).not.toMatch(/[ក-៿]/);
    fireEvent.click(screen.getByRole("radio", { name: /Customer support/ }));
    expect(onChange).toHaveBeenCalledWith("support_bot");
  });

  it("goal cards are translated in Khmer", () => {
    render(<I18nProvider lang="km"><GoalCards value="brand_voice" onChange={() => {}} /></I18nProvider>);
    expect(document.body.textContent).toMatch(/[ក-៿]/);
    expect(screen.queryByText("Customer support")).toBeNull();
  });
});
