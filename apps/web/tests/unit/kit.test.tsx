import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Button, Field, Input } from "@/components/kit";
import { I18nProvider } from "@/lib/i18n";

describe("kit", () => {
  it("Field in English shows no Khmer sub-label", () => {
    render(<Field label="API key" km="សោ API" hint="Find it in your account page"><Input /></Field>);
    expect(screen.getByText("API key")).toBeInTheDocument();
    expect(screen.queryByText("សោ API")).toBeNull();
    expect(screen.getByText("Find it in your account page")).toBeInTheDocument();
  });

  it("Field in Khmer shows the Khmer sub-label", () => {
    render(<I18nProvider lang="km"><Field label="API key" km="សោ API"><Input /></Field></I18nProvider>);
    const km = screen.getByText("សោ API");
    expect(km.className).toContain("font-khmer");
    expect(km.getAttribute("lang")).toBe("km");
  });

  it("Field shows an error in plain words", () => {
    render(<Field label="Email" error="That email is already used."><Input /></Field>);
    expect(screen.getByText("That email is already used.")).toBeInTheDocument();
  });

  it("Button primary uses brand-600", () => {
    render(<Button variant="primary">Save</Button>);
    expect(screen.getByRole("button", { name: "Save" }).className).toContain("bg-brand-600");
  });
});
