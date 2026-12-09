import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { PhaseTimeline } from "@/components/runs/phase-timeline";
import { etaInWords, money, phaseSteps, STEPS, statusBadge } from "@/components/runs/format";
import { KM } from "@/lib/i18n/km";
import { KM_RUNS } from "@/lib/i18n/km-runs";
import { I18nProvider, translate } from "@/lib/i18n";
import { RUN_FAILED, RUN_READY, RUN_TRAINING } from "../fixtures/runs";

const en = (s: string, v?: Record<string, string | number>) => translate("en", s, v);

describe("runs format", () => {
  it("phase timeline marks done/current/upcoming", () => {
    const steps = phaseSteps(RUN_TRAINING.status, RUN_TRAINING.stage);
    expect(steps.map((s) => s.label)).toEqual([
      "Renting a GPU", "Starting up", "Teaching your AI", "Checking quality", "Preparing downloads", "Saving", "Ready",
    ]);
    expect(steps.map((s) => s.state)).toEqual(["done", "done", "current", "upcoming", "upcoming", "upcoming", "upcoming"]);

    expect(phaseSteps("ready", "upload").every((s) => s.state === "done")).toBe(true);
    expect(phaseSteps("queued", null)[0].state).toBe("current");
    // A failure stops at the step it happened in (from the runner's stage), never further.
    expect(phaseSteps(RUN_FAILED.status, RUN_FAILED.stage).map((s) => s.state))
      .toEqual(["done", "done", "failed", "upcoming", "upcoming", "upcoming", "upcoming"]);

    render(<PhaseTimeline status={RUN_TRAINING.status} stage={RUN_TRAINING.stage} />);
    const current = screen.getByText("Teaching your AI").closest("li")!;
    expect(current).toHaveAttribute("aria-current", "step");
    expect(screen.getByText("Renting a GPU").closest("li")).toHaveAttribute("data-state", "done");
    expect(screen.getByText("Saving").closest("li")).toHaveAttribute("data-state", "upcoming");
  });

  it("eta formats in plain words", () => {
    expect(etaInWords(1500, en)).toBe("about 25 minutes left");
    expect(etaInWords(70, en)).toBe("about 1 minute left");
    expect(etaInWords(20, en)).toBe("less than a minute left");
    expect(etaInWords(60 * 60, en)).toBe("about 1 hour left");
    expect(etaInWords(2.6 * 3600, en)).toBe("about 2.5 hours left");
    expect(etaInWords(null, en)).toBe(null);
  });

  it("money shows two decimals", () => {
    expect(money(0.14)).toBe("$0.14");
    expect(money(2)).toBe("$2.00");
    expect(money(0.333)).toBe("$0.33");
    expect(money(12.5, (s) => String(s).replace(/\d/g, "#"))).toBe("$##.##");
  });

  it("every step and status word has Khmer", () => {
    const words = [...STEPS.flatMap((s) => [s.label, s.hint]),
      ...(["queued", "failed", "cancelled", "ready"] as const).map((s) => statusBadge(s).label)];
    expect(words.filter((w) => !KM_RUNS[w] && !KM[w])).toEqual([]);
    expect(translate("km", "about {n} minutes left", { n: "២៥" })).toMatch(/[ក-៿]/);
  });

  it("timeline in English shows no Khmer, and in Khmer it is translated", () => {
    const { container, unmount } = render(<PhaseTimeline status={RUN_READY.status} stage={RUN_READY.stage} />);
    expect(container.textContent).not.toMatch(/[ក-៿]/);
    unmount();
    render(<I18nProvider lang="km"><PhaseTimeline status={RUN_READY.status} stage={RUN_READY.stage} /></I18nProvider>);
    const list = screen.getByRole("list");
    expect(within(list).queryByText("Renting a GPU")).toBeNull();
  });
});
