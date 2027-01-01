import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { PipelineStages } from "@/components/scan/PipelineStages";

describe("scan analysis pipeline", () => {
  it("shows deterministic-only scan processing without an AI consent control", () => {
    render(<PipelineStages consentGiven={false} />);
    expect(screen.getByText("Deterministic signal analysis")).toBeTruthy();
    expect(screen.getByText("External AI review")).toBeTruthy();
    expect(screen.getByText("Not used")).toBeTruthy();
    expect(
      screen.getByText(
        "Disabled for scans. Submitted content is not sent to external AI providers.",
      ),
    ).toBeTruthy();
    expect(
      screen.getByText(
        "Scan results are produced by deterministic rules. External AI does not change scan scores or receive submitted scan content.",
      ),
    ).toBeTruthy();
    expect(screen.queryByText(/consent/i)).toBeNull();
    expect(screen.queryByText(/Groq second opinion/i)).toBeNull();
  });

  it("keeps comparisons deterministic-only", () => {
    render(<PipelineStages pipelineKind="comparison" consentGiven={false} />);
    expect(screen.getByText("Independent deterministic checks")).toBeTruthy();
    expect(screen.getByText("Side-by-side comparison")).toBeTruthy();
    expect(screen.queryByText(/Groq/i)).toBeNull();
  });

  it("does not claim intermediate completion while the server request is running", () => {
    render(<PipelineStages consentGiven={false} isRunning />);
    expect(screen.getByText("In progress")).toBeTruthy();
    expect(screen.getByText("Waiting")).toBeTruthy();
  });
});
