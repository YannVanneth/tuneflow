import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Logo, LogoMark } from "@/components/logo";
import { PRODUCT_NAME, PRODUCT_NAME_KM } from "@/lib/brand";
import { I18nProvider } from "@/lib/i18n";

describe("logo", () => {
  it("LogoMark renders an svg and no ក letter", () => {
    const { container } = render(<LogoMark />);
    expect(container.querySelector("svg")).not.toBeNull();
    expect(container.textContent ?? "").not.toContain("ក");
    expect(container.innerHTML).not.toContain("ក");
  });

  it("Logo in English shows the product name without Khmer", () => {
    const { container } = render(<Logo />);
    expect(screen.getByText(PRODUCT_NAME)).toBeInTheDocument();
    expect(screen.queryByText(PRODUCT_NAME_KM)).toBeNull();
    expect(container.querySelector("svg")).not.toBeNull();
  });

  it("Logo in Khmer adds the Khmer name", () => {
    render(<I18nProvider lang="km"><Logo /></I18nProvider>);
    expect(screen.getByText(PRODUCT_NAME_KM)).toBeInTheDocument();
  });
});
