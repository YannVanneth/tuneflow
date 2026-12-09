// New project: "Describe it in your own words" asks the AI for a draft, then creates the project with it.
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { DraftReply } from "@/lib/workflow-types";
import { TEMPLATES, WORKFLOW } from "../fixtures/workflows";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push, replace: push }) }));
vi.mock("next/link", () => ({ default: ({ children, href }: { children: React.ReactNode; href: string }) => <a href={href}>{children}</a> }));

import NewProject from "@/app/(app)/projects/new/page";

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

const DRAFT: DraftReply = {
  reply: "A helper that answers questions about your shop, saved to your computer.",
  template_id: "answer_questions", name: "Shop answers",
  graph: { ...TEMPLATES[0].graph, nodes: TEMPLATES[0].graph.nodes.map((n) => (n.type === "teach" ? { ...n, config: { effort: "thorough" } } : n)) },
  cost_usd: 0.002,
};

type Call = { url: string; method: string; body: unknown };
let calls: Call[];
beforeEach(() => {
  calls = [];
  push.mockReset();
  vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit = {}) => {
    const method = init.method ?? "GET";
    const body = typeof init.body === "string" ? JSON.parse(init.body) : undefined;
    calls.push({ url, method, body });
    if (url === "/api/templates") return json(TEMPLATES);
    if (url === "/api/workflows/draft") return json(DRAFT);
    if (url === "/api/workflows" && method === "POST") return json({ ...WORKFLOW, id: "wf_new", name: body.name, template_id: body.template_id });
    if (url === "/api/workflows/wf_new" && method === "PUT") return json({ ...WORKFLOW, id: "wf_new", ...body });
    return json({ detail: "not mocked" }, 404);
  }));
});
afterEach(() => vi.unstubAllGlobals());

describe("new project from a description", () => {
  it("draft creates project with the drafted graph", async () => {
    render(<NewProject />);
    const box = await screen.findByRole("textbox", { name: "Describe it in your own words" });
    // The goal cards stay as the other way in.
    expect(screen.getAllByRole("radio").length).toBe(TEMPLATES.length);
    fireEvent.change(box, { target: { value: "Answer questions about my shop from our FAQ" } });
    fireEvent.click(screen.getByRole("button", { name: "Draft my project" }));
    expect(await screen.findByText(DRAFT.reply)).toBeInTheDocument();
    expect(calls.find((c) => c.url === "/api/workflows/draft")!.body).toEqual({ description: "Answer questions about my shop from our FAQ" });
    expect(screen.getByText("$0.002")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Create this project" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/projects/wf_new"));
    expect(calls.find((c) => c.url === "/api/workflows" && c.method === "POST")!.body).toEqual({ name: "Shop answers", template_id: "answer_questions" });
    expect(calls.find((c) => c.method === "PUT")!.body).toEqual({ graph: DRAFT.graph });
  });

  it("a failed draft shows a plain message and the goal cards still work", async () => {
    vi.mocked(fetch).mockImplementation(async (url) => (url === "/api/templates" ? json(TEMPLATES)
      : json({ detail: "Your monthly budget is used up, so the AI helper can't answer. Ask your admin to raise it." }, 402)));
    render(<NewProject />);
    fireEvent.change(await screen.findByRole("textbox", { name: "Describe it in your own words" }), { target: { value: "a shop helper" } });
    fireEvent.click(screen.getByRole("button", { name: "Draft my project" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Your monthly budget is used up");
    expect(screen.getAllByRole("radio")[0]).toBeEnabled();
  });
});
