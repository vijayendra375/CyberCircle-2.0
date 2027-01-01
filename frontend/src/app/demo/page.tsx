"use client";

import { useState, type FormEvent } from "react";

import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { PipelineStages } from "@/components/scan/PipelineStages";
import { api, errorMessage } from "@/lib/api";
import type { DemoScanResult, RiskLevel } from "@/lib/types";

type ScanKind = "message" | "url";

function riskClasses(level: RiskLevel): string {
  switch (level) {
    case "critical":
    case "high":
      return "border-red-300 bg-red-50 text-red-900";
    case "medium":
      return "border-amber-300 bg-amber-50 text-amber-950";
    default:
      return "border-slate-300 bg-slate-50 text-slate-800";
  }
}

export default function PublicDemoPage() {
  const [kind, setKind] = useState<ScanKind>("message");
  const [input, setInput] = useState("");
  const [result, setResult] = useState<DemoScanResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [aiConsent, setAiConsent] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (loading || !input.trim()) return;
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      const response =
        kind === "message"
          ? await api.scans.demoMessage({ text: input.trim(), ai_analysis_consent: aiConsent })
          : await api.scans.demoUrl({ url: input.trim(), ai_analysis_consent: aiConsent });
      setResult(response);
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setLoading(false);
    }
  }

  function changeKind(next: ScanKind) {
    setKind(next);
    setInput("");
    setAiConsent(false);
    setResult(null);
    setError(null);
  }

  return (
    <main className="mx-auto min-h-screen w-full max-w-4xl px-4 py-8 sm:px-6 lg:py-12">
      <header className="mb-8">
        <p className="text-sm font-semibold uppercase tracking-wide text-blue-700">CyberCircle 2.0 · Public demo</p>
        <h1 className="mt-2 text-3xl font-bold tracking-tight text-slate-950 sm:text-4xl">Try a scam scan</h1>
        <p className="mt-3 max-w-2xl text-base leading-7 text-slate-700">
          Test the deterministic warning-sign scanner without creating an account. Use fictional examples only.
        </p>
      </header>

      <Card className="space-y-5">
        <div className="flex flex-wrap gap-2" aria-label="Scan type">
          <button
            type="button"
            aria-pressed={kind === "message"}
            onClick={() => changeKind("message")}
            className={`min-h-11 rounded-lg border px-4 py-2 text-sm font-semibold focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-700 ${kind === "message" ? "border-blue-700 bg-blue-50 text-blue-900" : "border-slate-300 text-slate-700 hover:bg-slate-50"}`}
          >
            Message
          </button>
          <button
            type="button"
            aria-pressed={kind === "url"}
            onClick={() => changeKind("url")}
            className={`min-h-11 rounded-lg border px-4 py-2 text-sm font-semibold focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-700 ${kind === "url" ? "border-blue-700 bg-blue-50 text-blue-900" : "border-slate-300 text-slate-700 hover:bg-slate-50"}`}
          >
            Link
          </button>
        </div>

        <form onSubmit={(event) => void handleSubmit(event)} className="space-y-4">
          <label htmlFor="demo-scan-input" className="block text-sm font-semibold text-slate-900">
            {kind === "message" ? "Message text" : "URL string"}
          </label>
          {kind === "message" ? (
            <textarea
              id="demo-scan-input"
              value={input}
              onChange={(event) => setInput(event.target.value.slice(0, 10000))}
              rows={7}
              maxLength={10000}
              placeholder="Example: Your bank account will be blocked today. Complete KYC at the link below..."
              className="block w-full rounded-xl border border-slate-300 bg-white p-3 text-sm text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-200"
              disabled={loading}
            />
          ) : (
            <input
              id="demo-scan-input"
              type="text"
              inputMode="url"
              autoComplete="off"
              value={input}
              onChange={(event) => setInput(event.target.value.slice(0, 2048))}
              maxLength={2048}
              placeholder="https://example.invalid/verify"
              className="block min-h-12 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-200"
              disabled={loading}
            />
          )}
          <p className="text-xs leading-5 text-slate-600">
            Do not enter real passwords, OTPs, PINs, bank details, private messages, or personal information. Submitted links are analysed as text and are never opened or fetched.
          </p>
          <label className="flex items-start gap-3 rounded-xl border border-slate-200 bg-slate-50 p-3 text-sm text-slate-700">
            <input
              type="checkbox"
                aria-label="Send demo content to Groq for optional review"
              checked={aiConsent}
              onChange={(event) => setAiConsent(event.target.checked)}
              disabled={loading}
              className="mt-0.5 h-4 w-4 rounded border-slate-300 text-blue-700 focus:ring-blue-600"
            />
            <span>
              <span className="block font-semibold text-slate-900">Allow optional AI second opinion</span>
              If selected, the submitted text is sent to Groq, an external AI provider. Use fictional examples only. Leave unchecked for deterministic-only analysis.
            </span>
          </label>

          {error ? <Alert tone="error" role="alert">{error}</Alert> : null}
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span className="text-xs text-slate-500" aria-live="polite">
              {input.length} / {kind === "message" ? "10,000" : "2,048"} characters
            </span>
            <Button type="submit" disabled={loading || !input.trim()} loading={loading}>
              {loading ? "Analyzing…" : "Analyze"}
            </Button>
          </div>
        </form>
      </Card>

      {loading ? <div className="mt-6"><PipelineStages consentGiven={aiConsent} isRunning /></div> : null}

      {result ? (
        <section aria-labelledby="demo-result-heading" className="mt-6 space-y-4" data-testid="demo-result">
          <PipelineStages aiStatus={result.ai_status} aiExplanation={result.ai_explanation} consentGiven={aiConsent} />
          <Card>
            <div className={`rounded-xl border p-4 ${riskClasses(result.risk_level)}`}>
              <p className="text-xs font-bold uppercase tracking-wide">Risk assessment</p>
              <h2 id="demo-result-heading" className="mt-1 text-2xl font-bold">
                {result.risk_level.toUpperCase()} · {result.risk_score}/100
              </h2>
              <p className="mt-2 text-sm leading-6">{result.explanation}</p>
              <p className="mt-2 text-xs">Analysis confidence: {Math.round(result.confidence * 100)}%</p>
            </div>
            <h3 className="mt-6 text-lg font-semibold text-slate-950">Detected warning signs</h3>
            {result.findings.length ? (
              <ul className="mt-3 space-y-3">
                {result.findings.map((finding) => (
                  <li key={finding.rule_id} className="rounded-xl border border-slate-200 p-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <h4 className="font-semibold text-slate-900">{finding.title}</h4>
                      <span className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-semibold text-slate-700">
                        {finding.severity.toUpperCase()}
                      </span>
                    </div>
                    <p className="mt-2 text-sm leading-6 text-slate-700">{finding.description}</p>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="mt-3 text-sm text-slate-600">No warning signs were detected by the current rules. This is not proof that the content is safe.</p>
            )}
            <p className="mt-5 text-xs leading-5 text-slate-500">
              This is a heuristic educational tool, not a guarantee or a substitute for your bank, platform, or cybercrime authorities.
            </p>
          </Card>
        </section>
      ) : null}
    </main>
  );
}
