import { Card } from "@/components/ui/Card";

interface PipelineStagesProps {
  aiStatus?: string | null;
  aiExplanation?: string | null;
  consentGiven: boolean;
  isRunning?: boolean;
  pipelineKind?: "scan" | "comparison";
}

/** Honest representation of the deterministic scan pipeline. */
export function PipelineStages({
  isRunning = false,
  pipelineKind = "scan",
}: PipelineStagesProps) {
  const isComparison = pipelineKind === "comparison";
  const stages = [
    {
      number: "1",
      title: "Deterministic signal analysis",
      detail: isRunning
        ? "Checking message or URL indicators"
        : "Completed; findings and evidence are authoritative",
      state: isRunning ? "In progress" : "Completed",
    },
    {
      number: "2",
      title: isComparison ? "Independent deterministic checks" : "External AI review",
      detail: isComparison
        ? "Both inputs are evaluated using the same deterministic rules"
        : "Disabled for scans. Submitted content is not sent to external AI providers.",
      state: isComparison ? "Completed" : "Not used",
    },
    {
      number: "3",
      title: isComparison ? "Side-by-side comparison" : "Final risk assessment",
      detail: isComparison
        ? "Shared and differing indicators are shown for both inputs"
        : isRunning
          ? "Waiting for the backend response"
          : "Deterministic risk score and safety guidance are ready",
      state: isRunning ? "Waiting" : "Completed",
    },
  ];

  return (
    <Card>
      <div className="space-y-3" aria-live={isRunning ? "polite" : "off"}>
        <div>
          <h3 className="text-base font-semibold text-slate-900">Analysis pipeline</h3>
          <p className="mt-1 text-sm text-slate-600">
            Scan results are produced by deterministic rules. External AI does not change scan scores or receive submitted scan content.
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
      </div>
    </Card>
  );
}
