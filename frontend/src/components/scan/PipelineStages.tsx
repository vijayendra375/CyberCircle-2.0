import type { AiStatus } from "@/lib/types";

import { Card } from "@/components/ui/Card";

interface PipelineStagesProps {
  aiStatus?: AiStatus | null;
  aiExplanation?: string | null;
  consentGiven: boolean;
  isRunning?: boolean;
  pipelineKind?: "scan" | "comparison";
}

/** Honest UI representation of the server-side scan stages; never invents progress. */
export function PipelineStages({
  aiStatus = "not_requested",
  aiExplanation,
  consentGiven,
  isRunning = false,
  pipelineKind = "scan",
}: PipelineStagesProps) {
  const aiState = pipelineKind === "comparison"
    ? "Not used for comparison"
    : isRunning
    ? consentGiven
      ? "Runs after deterministic analysis"
      : "Not requested — consent not provided"
    : aiStatus === "succeeded"
      ? "Completed"
      : aiStatus === "not_requested"
        ? "Not requested"
        : "Unavailable — deterministic result retained";

  const finalState = isRunning
    ? "Waiting for analysis"
    : pipelineKind === "comparison"
      ? "Deterministic comparison completed"
      : aiStatus === "succeeded"
        ? "Combined risk assessment completed"
        : "Deterministic risk assessment completed";

  const stages = [
    {
      number: "1",
      title: "Deterministic signal analysis",
      detail: isRunning ? "Checking message or URL indicators" : "Completed; findings and evidence are authoritative",
      state: isRunning ? "In progress" : "Completed",
    },
    {
      number: "2",
      title: pipelineKind === "comparison" ? "Groq second opinion" : "Optional Groq second opinion",
      detail: pipelineKind === "comparison"
        ? "Both sides are evaluated by the deterministic detector"
        : aiStatus === "succeeded"
        ? "AI explanation and risk review received"
        : aiStatus === "not_requested"
          ? "Submitted content was not sent to Groq"
          : "The scan remains usable without AI",
      state: aiState,
    },
    {
      number: "3",
      title: pipelineKind === "comparison" ? "Side-by-side comparison" : "Final risk assessment",
      detail: pipelineKind === "comparison"
        ? "Shared and differing indicators are shown for both inputs"
        : isRunning ? "Waiting for the backend response" : "Risk score and safety guidance are ready",
      state: finalState,
    },
  ];

  return (
    <Card>
      <div className="space-y-3" aria-live={isRunning ? "polite" : "off"}>
        <div>
          <h3 className="text-base font-semibold text-slate-900">Analysis pipeline</h3>
          <p className="mt-1 text-sm text-slate-600">
            Each stage reports its real status. AI review is optional and never replaces deterministic findings.
          </p>
        </div>
        <ol className="space-y-3">
          {stages.map((stage) => (
            <li key={stage.number} className="flex gap-3 rounded-lg border border-slate-200 p-3">
              <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-slate-100 text-sm font-semibold text-slate-700">
                {stage.number}
              </span>
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="text-sm font-semibold text-slate-900">{stage.title}</p>
                  <span className="text-xs font-medium text-slate-600">{stage.state}</span>
                </div>
                <p className="mt-1 text-xs text-slate-600">{stage.detail}</p>
              </div>
            </li>
          ))}
        </ol>
        {aiExplanation ? (
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
            <p className="text-sm font-semibold text-slate-900">Groq review (secondary)</p>
            <p className="mt-1 whitespace-pre-wrap text-sm text-slate-700">{aiExplanation}</p>
            <p className="mt-2 text-xs text-slate-500">
              Model confidence is an estimate, not a measured accuracy rate.
            </p>
          </div>
        ) : null}
      </div>
    </Card>
  );
}
