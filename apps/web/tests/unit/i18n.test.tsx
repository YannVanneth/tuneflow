import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { I18nProvider, useI18n } from "@/lib/i18n";

function Probe({ text, n }: { text?: string; n?: number | string }) {
  const { lang, t, num } = useI18n();
  return (
    <div>
      <span data-testid="lang">{lang}</span>
      {text !== undefined && <span data-testid="t">{t(text)}</span>}
      {n !== undefined && <span data-testid="num">{num(n)}</span>}
    </div>
  );
}

describe("i18n", () => {
  it("t() falls back to English", () => {
    render(<I18nProvider lang="km"><Probe text="Untranslated thing" /></I18nProvider>);
    expect(screen.getByTestId("lang")).toHaveTextContent("km");
    expect(screen.getByTestId("t").textContent).toBe("Untranslated thing");
  });

  it("t() translates known keys", () => {
    render(<I18nProvider lang="km"><Probe text="Settings" /></I18nProvider>);
    expect(screen.getByTestId("t").textContent).toBe("ការកំណត់");
  });

  it("t() returns English when lang is en", () => {
    render(<I18nProvider lang="en"><Probe text="Settings" /></I18nProvider>);
    expect(screen.getByTestId("t").textContent).toBe("Settings");
  });

  it("num() uses Khmer digits in km", () => {
    const { unmount } = render(<I18nProvider lang="km"><Probe n={2026} /></I18nProvider>);
    expect(screen.getByTestId("num").textContent).toBe("២០២៦");
    unmount();
    render(<I18nProvider lang="en"><Probe n={2026} /></I18nProvider>);
    expect(screen.getByTestId("num").textContent).toBe("2026");
  });

  it("setLang writes document.documentElement.lang", async () => {
    function Switcher() {
      const { setLang } = useI18n();
      return <button onClick={() => setLang("km")}>km</button>;
    }
    render(<I18nProvider lang="en"><Switcher /><Probe /></I18nProvider>);
    expect(document.documentElement.lang).toBe("en");
    screen.getByText("km").click();
    await screen.findByText("km", { selector: "[data-testid=lang]" });
    expect(document.documentElement.lang).toBe("km");
  });
});
