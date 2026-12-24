"use client";

import { useCallback, useMemo, useState } from "react";
import {
  Background,
  Controls,
  Handle,
  Position,
  ReactFlow,
  type Edge,
  type Node,
  type NodeMouseHandler,
  type NodeProps,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";

import { Badge } from "@/components/ui/Badge";
import { toFlowElements } from "@/lib/graph-flow";
import { useI18n, type TranslationKey } from "@/lib/i18n";
import { formatPercent } from "@/lib/format";
import type { GraphNode, ScanGraph } from "@/lib/types";

/**
 * Interactive evidence graph (feature 21), rendered with React Flow.
 *
 * Every node/edge comes from the API graph payload, which is built strictly
 * from stored scan data (no decorative or fabricated relationships). The
 * findings/evidence list on the page remains the accessible equivalent;
 * this canvas adds pan/zoom/click-to-inspect for sighted users.
 *
 * Loaded via `next/dynamic` with `ssr: false` from the scan detail page
 * (React Flow measures the DOM and must not run during server rendering).
 */

const NODE_STYLES: Record<string, string> = {
  scan: "border-brand-600 bg-brand-50 text-brand-900",
  assessment: "border-slate-400 bg-slate-100 text-slate-900",
  finding: "border-amber-400 bg-amber-50 text-amber-900",
  evidence: "border-slate-300 bg-white text-slate-700",
  recommendation: "border-emerald-400 bg-emerald-50 text-emerald-900",
  limitation: "border-slate-300 bg-slate-50 text-slate-500 border-dashed",
};

function GraphNodeView({ data, type, selected }: NodeProps) {
  const label = typeof data.label === "string" ? data.label : "";
  const style = NODE_STYLES[type ?? ""] ?? NODE_STYLES.evidence;
  return (
    <div
      className={`max-w-56 rounded-xl border-2 px-3 py-2 text-center text-xs font-medium shadow-sm transition-shadow ${style} ${
        selected ? "ring-2 ring-brand-500 ring-offset-1" : ""
      }`}
    >
      {/* Custom node types MUST render explicit handles or React Flow
          cannot attach edges (error #008). The graph is top-down, so
          target=top / source=bottom; handles are visually hidden. */}
      <Handle
        type="target"
        position={Position.Top}
        className="!h-1.5 !w-1.5 !border-0 !bg-slate-300"
      />
      <span className="block break-words">{label}</span>
      <Handle
        type="source"
        position={Position.Bottom}
        className="!h-1.5 !w-1.5 !border-0 !bg-slate-300"
      />
    </div>
  );
}

const nodeTypes = {
  scan: GraphNodeView,
  assessment: GraphNodeView,
  finding: GraphNodeView,
  evidence: GraphNodeView,
  recommendation: GraphNodeView,
  limitation: GraphNodeView,
};

function stringOrEmpty(value: unknown): string {
  return typeof value === "string" ? value : "";
}

function NodeDetailPanel({ node }: { node: GraphNode }) {
  const { t } = useI18n();
  const data = node.data;
  const rows: Array<{ label: string; value: string }> = [];

  switch (node.type) {
    case "scan":
      rows.push({ label: t("scanDetail.nodeKind"), value: stringOrEmpty(data.kind) });
      rows.push({
        label: t("scanDetail.nodeExcerpt"),
        value: stringOrEmpty(data.excerpt),
      });
      break;
    case "assessment": {
      const score = data.risk_score;
      rows.push({
        label: t("scanDetail.nodeScore"),
        value: typeof score === "number" ? `${score} / 100` : "",
      });
      rows.push({
        label: t("scanDetail.nodeLevel"),
        value: stringOrEmpty(data.risk_level),
      });
      const confidence = data.confidence;
      rows.push({
        label: t("scanDetail.nodeConfidence"),
        value: typeof confidence === "number" ? formatPercent(confidence) : "",
      });
      rows.push({
        label: t("scanDetail.nodeVersion"),
        value: stringOrEmpty(data.scoring_version),
      });
      break;
    }
    case "finding":
      rows.push({ label: t("scanDetail.nodeRule"), value: stringOrEmpty(data.rule_id) });
      rows.push({
        label: t("scanDetail.findingCategory"),
        value: stringOrEmpty(data.category),
      });
      rows.push({
        label: t("scanDetail.severity"),
        value: stringOrEmpty(data.severity),
      });
      rows.push({
        label: t("scanDetail.nodeWeight"),
        value: typeof data.weight === "number" ? String(data.weight) : "",
      });
      break;
    case "evidence":
      rows.push({
        label: t("scanDetail.nodeClass"),
        value: stringOrEmpty(data.evidence_class),
      });
      rows.push({
        label: t("scanDetail.nodeSource"),
        value: stringOrEmpty(data.source),
      });
      rows.push({ label: t("scanDetail.nodeNotes"), value: stringOrEmpty(data.notes) });
      break;
    case "recommendation":
      rows.push({
        label: t("scanDetail.findingCategory"),
        value: stringOrEmpty(data.category) || "General",
      });
      rows.push({ label: t("scanDetail.nodeText"), value: stringOrEmpty(data.text) });
      break;
    case "limitation":
      rows.push({
        label: t("scanDetail.nodeLimitation"),
        value: stringOrEmpty(data.label),
      });
      break;
  }

  return (
    <div
      className="rounded-xl border border-slate-200 bg-slate-50/70 p-4"
      data-testid="graph-node-detail"
    >
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone="brand">
          {t(`scanDetail.nodeType.${node.type}` as TranslationKey)}
        </Badge>
        <span className="text-sm font-semibold text-slate-900">
          {stringOrEmpty(data.label)}
        </span>
      </div>
      <dl className="mt-3 space-y-1.5 text-sm">
        {rows
          .filter((row) => row.value)
          .map((row) => (
            <div key={row.label} className="flex gap-2">
              <dt className="w-32 shrink-0 text-xs font-medium uppercase tracking-wide text-slate-500">
                {row.label}
              </dt>
              <dd className="min-w-0 break-words text-slate-700">{row.value}</dd>
            </div>
          ))}
      </dl>
    </div>
  );
}

export default function EvidenceGraph({ graph }: { graph: ScanGraph }) {
  const { t } = useI18n();
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const { nodes, edges } = useMemo(() => toFlowElements(graph), [graph]);
  const selected = useMemo(
    () => graph.nodes.find((node) => node.id === selectedId) ?? null,
    [graph, selectedId],
  );

  const onNodeClick: NodeMouseHandler = useCallback((_event, node) => {
    setSelectedId(node.id);
  }, []);

  if (nodes.length === 0) {
    return (
      <p className="rounded-lg bg-slate-50 p-4 text-sm text-slate-600">
        {t("scanDetail.graphEmpty")}
      </p>
    );
  }

  return (
    <div className="space-y-3">
      {/* Canvas is desktop-only; below md the accessible list below is the
          default view (feature 21 spec). The list is ALWAYS in the DOM, so
          keyboard and screen-reader users get an equivalent experience. */}
      <div
        className="hidden h-80 w-full overflow-hidden rounded-xl border border-slate-200 md:block md:h-96"
        data-testid="evidence-graph-canvas"
      >
        <ReactFlow
          nodes={nodes as Node[]}
          edges={edges as Edge[]}
          nodeTypes={nodeTypes}
          onNodeClick={onNodeClick}
          fitView
          fitViewOptions={{ padding: 0.2 }}
          minZoom={0.15}
          maxZoom={1.6}
          nodesConnectable={false}
          deleteKeyCode={null}
          proOptions={{ hideAttribution: false }}
        >
          <Background gap={24} size={1} />
          <Controls showInteractive={false} />
        </ReactFlow>
      </div>

      {/* Keyboard- and screen-reader-friendly equivalent of the canvas. */}
      <details className="rounded-xl border border-slate-200 bg-white p-3" data-testid="graph-node-list">
        <summary className="cursor-pointer text-sm font-medium text-slate-700">
          {t("scanDetail.graphListSummary")}
        </summary>
        <ul className="mt-2 space-y-1.5">
          {graph.nodes.map((node) => (
            <li key={node.id} className="flex flex-wrap items-baseline gap-2 text-sm">
              <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600">
                {t(`scanDetail.nodeType.${node.type}` as TranslationKey)}
              </span>
              <span className="min-w-0 break-words text-slate-700">
                {stringOrEmpty(node.data.label)}
              </span>
            </li>
          ))}
        </ul>
      </details>

      {selected ? (
        <NodeDetailPanel node={selected} />
      ) : (
        <p className="text-xs text-slate-500">{t("scanDetail.nodeClickHint")}</p>
      )}
      <p className="text-xs text-slate-500">{t("scanDetail.graphNote")}</p>
    </div>
  );
}