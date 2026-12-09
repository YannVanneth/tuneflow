import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Logo, LogoMark } from "@/components/logo";
import { PRODUCT_NAME } from "@/lib/brand";

describe("logo", () => {
  it("LogoMark renders an svg and no ក letter", () => {
    const { container } = render(<LogoMark />);
    expect(container.querySelector("svg")).not.toBeNull();
    expect(container.textContent ?? "").not.toContain("ក");
    expect(container.innerHTML).not.toContain("ក");
  });

  it("Logo shows the product name with a Khmer sub-label", () => {
    const { container } = render(<Logo />);
    expect(screen.getByText(PRODUCT_NAME)).toBeInTheDocument();
    expect(container.querySelector(".font-khmer")).not.toBeNull();
    expect(container.querySelector("svg")).not.toBeNull();
  });
});
