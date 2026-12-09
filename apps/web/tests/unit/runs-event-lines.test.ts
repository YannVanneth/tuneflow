import { describe, expect, it } from "vitest";
import { eventLine } from "@/components/runs/run-view";
import type { RunEventOut } from "@/lib/runs-types";

// Shaped exactly as GET /api/runs/{id}/events returns them: the runner event minus run_id/seq/ts/kind.
const ev = (kind: RunEventOut["kind"], data: Record<string, unknown>): RunEventOut => ({ seq: 1, ts: "2026-12-10T08:00:00Z", kind, data });

describe("technical log lines", () => {
  it("artifact lines name the artifact kind the API stores", () => {
    expect(eventLine(ev("artifact", { artifact_kind: "gguf", uri: "/workspace/out/model-q4_k_m.gguf", size_bytes: 2e9, meta: {} })))
      .toEqual({ text: "artifact gguf /workspace/out/model-q4_k_m.gguf", tone: "muted" });
  });

  it("failure lines show the code and, for admins, the detail", () => {
    expect(eventLine(ev("failure", { code: "out_of_memory", detail: "CUDA OOM at step 12" })))
      .toEqual({ text: "out_of_memory: CUDA OOM at step 12", tone: "error" });
    // Members get no detail from the API.
    expect(eventLine(ev("failure", { code: "out_of_memory" }))).toEqual({ text: "out_of_memory", tone: "error" });
  });
});
