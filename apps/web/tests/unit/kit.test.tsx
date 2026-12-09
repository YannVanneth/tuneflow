import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Button, Field, Input } from "@/components/kit";

describe("kit", () => {
  it("Field shows English label and Khmer sub-label", () => {
    render(<Field label="API key" km="សោ API" hint="Find it in your account page"><Input /></Field>);
    expect(screen.getByText("API key")).toBeInTheDocument();
    const km = screen.getByText("សោ API");
    expect(km).toBeInTheDocument();
    expect(km.className).toContain("font-khmer");
    expect(screen.getByText("Find it in your account page")).toBeInTheDocument();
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
