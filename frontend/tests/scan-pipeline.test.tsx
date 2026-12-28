import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { PipelineStages } from "@/components/scan/PipelineStages";

describe("scan analysis pipeline", () => {
  it("shows the optional AI stage as not requested by default", () => {
    render(<PipelineStages consentGiven={false} />);
    expect(screen.getByText("Deterministic signal analysis")).toBeTruthy();
    expect(screen.getByText("Optional Groq second opinion")).toBeTruthy();
    expect(screen.getByText("Not requested")).toBeTruthy();
    expect(screen.getByText("Submitted content was not sent to Groq")).toBeTruthy();
  });

  it("shows the real Groq result and secondary explanation", () => {
    render(
      <PipelineStages
        consentGiven
        aiStatus="succeeded"
        aiExplanation="Additional review completed."
      />,
    );
    expect(screen.getAllByText("Completed")).toHaveLength(2);
    expect(screen.getByText("Combined risk assessment completed")).toBeTruthy();
    expect(screen.getByText("Additional review completed.")).toBeTruthy();
    expect(screen.getByText("Model confidence is an estimate, not a measured accuracy rate.")).toBeTruthy();
  });

  it("labels comparison as deterministic-only", () => {
    render(<PipelineStages pipelineKind="comparison" consentGiven={false} />);
    expect(screen.getByText("Not used for comparison")).toBeTruthy();
    expect(screen.getByText("Deterministic comparison completed")).toBeTruthy();
  });

  it("does not claim intermediate completion while the server request is running", () => {
    render(<PipelineStages consentGiven isRunning />);
    expect(screen.getByText("In progress")).toBeTruthy();
    expect(screen.getByText("Waiting for analysis")).toBeTruthy();
  });
});
