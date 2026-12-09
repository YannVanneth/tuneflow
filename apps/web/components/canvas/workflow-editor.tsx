"use client";
// CONTRACT STUB (M5 Task 1). Task 4 replaces the body with the real canvas (@xyflow/react); the props stay.
// The project page (Task 5) renders this and owns loading, saving, checking and starting.
import type { CheckResult, Graph, NodeType } from "@/lib/workflow-types";

export interface WorkflowEditorProps {
  graph: Graph;
  nodeTypes: NodeType[];
  /** The latest check of this graph; null while the first check is loading. */
  check: CheckResult | null;
  /** Every edit (move, connect, add, delete, change a field, "Fix it for me") calls this with the new graph. */
  onChange: (graph: Graph) => void;
  readOnly?: boolean;
}

export function WorkflowEditor({ graph, nodeTypes }: WorkflowEditorProps) {
  const label = (t: string) => nodeTypes.find((n) => n.type === t)?.label ?? t;
  return (
    <ol data-testid="workflow-editor-stub" className="flex flex-wrap gap-2 p-4">
      {graph.nodes.map((n) => (
        <li key={n.id} className="rounded border border-neutral-200 bg-white px-3 py-2 text-sm">
          {label(n.type)}
        </li>
      ))}
    </ol>
  );
}
