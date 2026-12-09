// The project page with the real canvas editor (not a stand-in): "Fix N things" opens the step with the first problem.
import "./canvas-xyflow-mock";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CHECK_PROBLEMS, MODELS, NODE_TYPES, WORKFLOW } from "../fixtures/workflows";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), replace: vi.fn() }) }));
vi.mock("next/link", () => ({ default: ({ children, href }: { children: React.ReactNode; href: string }) => <a href={href}>{children}</a> }));

import { ProjectView } from "@/components/projects/project-view";

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

const scrolled: Element[] = [];

beforeEach(() => {
  scrolled.length = 0;
  Element.prototype.scrollIntoView = function (this: Element) { scrolled.push(this); };
  vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit = {}) => {
    const method = init.method ?? "GET";
    if (url === "/api/node-types") return json(NODE_TYPES);
    if (url === "/api/models") return json(MODELS);
    if (url === "/api/datasets") return json([]);
    if (url === `/api/workflows/${WORKFLOW.id}` && method === "GET") return json(WORKFLOW);
    if (url === `/api/workflows/${WORKFLOW.id}` && method === "PUT") return json(WORKFLOW);
    if (url === `/api/workflows/${WORKFLOW.id}/check`) return json(CHECK_PROBLEMS);
    return json({ detail: "not mocked" }, 404);
  }));
});
afterEach(() => vi.unstubAllGlobals());

const settle = () => act(async () => { await new Promise((r) => setTimeout(r, 20)); });

describe("project page with the real canvas", () => {
  it("renders the canvas editor, not a stand-in", async () => {
    render(<ProjectView id={WORKFLOW.id} />);
    expect(await screen.findByRole("group", { name: "Project canvas" })).toBeInTheDocument();
    await settle();
    expect(screen.getByRole("button", { name: "Add a step" })).toBeInTheDocument();
  });

  it("Fix N things opens and shows the step with the first problem", async () => {
    render(<ProjectView id={WORKFLOW.id} />);
    const fixAll = await screen.findByRole("button", { name: /Fix 3 things before starting/ });
    await settle();
    expect(screen.queryByRole("region", { name: "Step settings" })).toBeNull();
    fireEvent.click(fixAll);
    const settings = await screen.findByRole("region", { name: "Step settings" });
    // The first problem is on "Your training data" (n1): its settings open, with its problem.
    expect(within(settings).getByRole("heading", { level: 2 })).toHaveTextContent("Your training data");
    expect(within(settings).getAllByText(CHECK_PROBLEMS.problems[0].message).length).toBeGreaterThan(0);
    await waitFor(() => expect(scrolled.some((el) => el.getAttribute("data-id") === "n1")).toBe(true));
  });
});
