/**
 * Pure mapping from the API's evidence-graph payload to React Flow elements.
 * Kept separate from the component so it is unit-testable in jsdom without
 * rendering React Flow (which needs real layout measurements).
 */

import type { GraphEdge, GraphNode, ScanGraph } from "@/lib/types";

export interface FlowNode {
  id: string;
  type: string;
  position: { x: number; y: number };
  data: Record<string, unknown>;
}

export interface FlowEdge {
  id: string;
  source: string;
  target: string;
  label?: string;
  type: string;
}

export interface FlowElements {
  nodes: FlowNode[];
  edges: FlowEdge[];
}

/** Convert API graph nodes to React Flow nodes (pass-through + defaults). */
export function toFlowNodes(nodes: GraphNode[]): FlowNode[] {
  return nodes.map((node) => ({
    id: node.id,
    type: node.type,
    position: { x: node.position.x, y: node.position.y },
    data: { ...node.data },
  }));
}

/** Convert API graph edges to React Flow edges (label defaults to empty). */
export function toFlowEdges(edges: GraphEdge[]): FlowEdge[] {
  return edges.map((edge) => ({
    id: edge.id,
    source: edge.source,
    target: edge.target,
    label: edge.label ?? undefined,
    type: "default",
  }));
}

export function toFlowElements(graph: ScanGraph): FlowElements {
  return { nodes: toFlowNodes(graph.nodes), edges: toFlowEdges(graph.edges) };
}

/**
 * Integrity check used by the component before rendering: every edge must
 * reference existing nodes. Returns the offending edge ids (empty = valid).
 */
export function validateGraph(graph: ScanGraph): string[] {
  const ids = new Set(graph.nodes.map((n) => n.id));
  const bad: string[] = [];
  for (const edge of graph.edges) {
    if (!ids.has(edge.source) || !ids.has(edge.target)) bad.push(edge.id);
  }
  return bad;
}