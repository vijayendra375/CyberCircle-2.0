import { describe, expect, it } from "vitest";

import { toFlowElements, toFlowEdges, toFlowNodes, validateGraph } from "@/lib/graph-flow";
import type { ScanGraph } from "@/lib/types";

const graph: ScanGraph = {
  nodes: [
    {
      id: "scan-7",
      type: "scan",
      position: { x: 0, y: 0 },
      data: { label: "Scan #7", kind: "message", excerpt: "Send me your OTP…" },
    },
    {
      id: "assessment-7",
      type: "assessment",
      position: { x: 0, y: 150 },
      data: { label: "Risk 100/100 · critical", risk_score: 100, risk_level: "critical", confidence: 0.86 },
    },
    {
      id: "finding-11",
      type: "finding",
      position: { x: -120, y: 300 },
      data: { label: "OTP requested", rule_id: "MSG.CREDENTIAL.OTP_REQUEST", severity: "high", weight: 30 },
    },
  ],
  edges: [
    { id: "e-scored-7", source: "scan-7", target: "assessment-7", label: "scored by" },
    { id: "e-triggered-11", source: "scan-7", target: "finding-11", label: "triggered" },
  ],
  truncated: false,
};

describe("graph-flow mapping", () => {
  it("passes nodes through with positions and data intact", () => {
    const nodes = toFlowNodes(graph.nodes);
    expect(nodes).toHaveLength(3);
    expect(nodes[0]).toEqual({
      id: "scan-7",
      type: "scan",
      position: { x: 0, y: 0 },
      data: { label: "Scan #7", kind: "message", excerpt: "Send me your OTP…" },
    });
    // Positions are never mutated into new object identities with drift.
    expect(nodes[1]?.position).toEqual({ x: 0, y: 150 });
  });

  it("maps edges and defaults missing labels", () => {
    const edges = toFlowEdges([
      ...graph.edges,
      { id: "e-unlabeled", source: "scan-7", target: "finding-11", label: null },
    ]);
    expect(edges).toHaveLength(3);
    expect(edges[0]).toEqual({
      id: "e-scored-7",
      source: "scan-7",
      target: "assessment-7",
      label: "scored by",
      type: "default",
    });
    expect(edges[2]?.label).toBeUndefined();
  });

  it("toFlowElements returns both collections", () => {
    const elements = toFlowElements(graph);
    expect(elements.nodes).toHaveLength(3);
    expect(elements.edges).toHaveLength(2);
  });

  it("validateGraph flags edges with dangling endpoints", () => {
    expect(validateGraph(graph)).toEqual([]);
    const broken: ScanGraph = {
      ...graph,
      edges: [...graph.edges, { id: "e-bad", source: "scan-7", target: "missing", label: null }],
    };
    expect(validateGraph(broken)).toEqual(["e-bad"]);
  });

  it("handles a zero-finding honest graph (scan + assessment only)", () => {
    const clean: ScanGraph = {
      nodes: graph.nodes.filter((n) => n.type !== "finding"),
      edges: graph.edges.filter((e) => e.id !== "e-triggered-11"),
      truncated: false,
    };
    const elements = toFlowElements(clean);
    expect(elements.nodes.map((n) => n.type)).toEqual(["scan", "assessment"]);
    expect(validateGraph(clean)).toEqual([]);
  });
});