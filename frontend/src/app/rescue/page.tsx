"use client";

import { useMemo, useState } from "react";

const RESCUE_PATHS = {
  clicked: {
    label: "I clicked a suspicious link",
    heading: "If you clicked a suspicious link",
    steps: [
      "Stop interacting with the page. Do not download files, approve prompts, or enter more information.",
      "If you entered a password, change it from the service's official app or website using a trusted device, then sign out other sessions.",
      "If you entered bank, card, or UPI details, contact your bank through its official app or the number on your card.",
      "Tell a trusted adult. If money may be at risk or has been lost, call 1930 promptly and report at cybercrime.gov.in.",
    ],
  },
  paid: {
    label: "I sent money",
    heading: "If you sent money to a suspected scammer",
    steps: [
      "Contact your bank or UPI app immediately through its official support channel. Ask them to block further transactions and register a dispute or fraud report.",
      "Call India's cyber-fraud helpline 1930 as soon as possible. Quick reporting can help the authorities and bank act sooner; recovery is not guaranteed.",
      "Keep the transaction reference, approximate time, amount, and relevant messages. Do not delete evidence or send more money to recover the first payment.",
      "Tell a trusted adult and submit the complaint at cybercrime.gov.in. Never share an OTP, PIN, or password with anyone claiming they can recover the money.",
    ],
  },
  credentials: {
    label: "I shared an OTP or password",
    heading: "If you shared an OTP, password, PIN, or account details",
    steps: [
      "From a trusted device, change the affected password using the official app or website. Do not use the link from the suspicious message.",
      "Sign out other sessions, review recovery details, and enable multi-factor authentication where available.",
      "If you shared a UPI PIN, card details, or banking credentials, contact your bank immediately through its official channel.",
      "Tell a trusted adult. If an account or money is at risk, call 1930 and report at cybercrime.gov.in.",
    ],
  },
  installed: {
    label: "I installed an app",
    heading: "If you installed an app sent by someone you do not trust",
    steps: [
      "Stop using the app. If someone appears to be controlling your device remotely, disconnect that device from the internet.",
      "Use a different trusted device to contact your bank and secure important accounts. Do not open banking apps on a device you suspect is being controlled.",
      "Ask a trusted adult to help review and remove the unfamiliar app and check whether it was granted Accessibility, device-admin, or screen-sharing access.",
      "Tell your bank if financial information may be exposed. Call 1930 if money is at risk or lost, and report at cybercrime.gov.in.",
    ],
  },
} as const;

type RescuePath = keyof typeof RESCUE_PATHS;

function redactNotes(value: string): string {
  return value
    .replace(/https?:\/\/\S+/gi, "[LINK]")
    .replace(/\b[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}\b/gi, "[EMAIL]")
    .replace(/\b[a-z0-9._-]+@[a-z0-9.-]+\b/gi, "[UPI ID]")
    .replace(/\b(otp|one[- ]time code|pin)\b(\s*(?:is|:|=)?\s*)\d{4,8}\b/gi, "$1$2[REDACTED]")
    .replace(/\b(password|passcode)\b\s*(?:is|:|=)\s*\S+/gi, "$1: [REDACTED]")
    .replace(/\b(account|card)\s*(?:number|no\.?)\s*[:#-]?\s*\d{8,19}\b/gi, "$1 number: [REDACTED]")
    .replace(/(?<!\d)(?:\+?91[\s-]?)?[6-9]\d{9}(?!\d)/g, "[PHONE]");
}

export default function ScamRescuePage() {
  const [selectedPath, setSelectedPath] = useState<RescuePath | null>(null);
  const [notes, setNotes] = useState("");
  const selected = selectedPath ? RESCUE_PATHS[selectedPath] : null;
  const summary = useMemo(() => {
    if (!selected) return "";
    const safeNotes = redactNotes(notes.trim());
    return [
      "CyberCircle incident summary",
      `Situation: ${selected.label}`,
      "Immediate guidance: Follow the steps shown on the Scam Rescue page and contact the relevant bank/service through official channels.",
      safeNotes ? `Additional notes (redacted): ${safeNotes}` : "Additional notes: Not provided.",
      "No passwords, OTPs, PINs, full account numbers, or private recovery codes should be included.",
    ].join("\n");
  }, [notes, selected]);

  return (
    <main className="mx-auto min-h-screen w-full max-w-4xl px-4 py-8 sm:px-6 lg:py-12">
      <header className="mb-8">
        <p className="text-sm font-semibold uppercase tracking-wide text-blue-700">CyberCircle 2.0 · Safety support</p>
        <h1 className="mt-2 text-3xl font-bold tracking-tight text-slate-950 sm:text-4xl">Scam Rescue</h1>
        <p className="mt-3 max-w-2xl text-base leading-7 text-slate-700">
          If you interacted with a suspicious message, take calm, practical steps. Choose what happened to see guidance.
        </p>
      </header>

      <section aria-labelledby="rescue-choice-heading" className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-7">
        <h2 id="rescue-choice-heading" className="text-xl font-semibold text-slate-950">What happened?</h2>
        <div className="mt-4 grid gap-3 sm:grid-cols-2">
          {(Object.entries(RESCUE_PATHS) as [RescuePath, (typeof RESCUE_PATHS)[RescuePath]][]).map(([key, path]) => (
            <button
              key={key}
              type="button"
              aria-pressed={selectedPath === key}
              onClick={() => setSelectedPath(key)}
              className={`min-h-14 rounded-xl border px-4 py-3 text-left text-sm font-semibold transition focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-700 ${selectedPath === key ? "border-blue-700 bg-blue-50 text-blue-950" : "border-slate-300 bg-white text-slate-800 hover:bg-slate-50"}`}
            >
              {path.label}
            </button>
          ))}
        </div>
      </section>

      {selected ? (
        <section aria-labelledby="rescue-steps-heading" className="mt-6 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-7">
          <h2 id="rescue-steps-heading" className="text-xl font-semibold text-slate-950">{selected.heading}</h2>
          <ol className="mt-4 list-decimal space-y-3 pl-5 text-sm leading-6 text-slate-800" data-testid="rescue-steps">
            {selected.steps.map((step) => <li key={step}>{step}</li>)}
          </ol>
          <div className="mt-6 rounded-xl border border-amber-300 bg-amber-50 p-4 text-sm leading-6 text-amber-950">
            <strong>Important:</strong> Tell a trusted adult. CyberCircle cannot freeze a bank account or guarantee recovery of money.
          </div>
          <div className="mt-5 flex flex-wrap items-center gap-4">
            <a className="inline-flex min-h-11 items-center rounded-lg bg-blue-700 px-4 py-2 font-semibold text-white underline-offset-4 hover:bg-blue-800 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-700" href="tel:1930">
              Call 1930
            </a>
            <a className="inline-flex min-h-11 items-center rounded-lg border border-blue-700 px-4 py-2 font-semibold text-blue-800 underline underline-offset-4 hover:bg-blue-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-700" href="https://cybercrime.gov.in/" target="_blank" rel="noopener noreferrer">
              Official cybercrime portal
            </a>
          </div>

          <div className="mt-8 border-t border-slate-200 pt-6">
            <h3 className="text-lg font-semibold text-slate-950">Redacted complaint summary</h3>
            <p className="mt-2 text-sm leading-6 text-slate-600">
              Optional: add a short description without private details. This summary is prepared in this page only; it is not submitted to CyberCircle or the authorities.
            </p>
            <label htmlFor="incident-notes" className="mt-4 block text-sm font-medium text-slate-800">
              Incident notes (do not enter passwords, OTPs, PINs, or full account details)
            </label>
            <textarea
              id="incident-notes"
              value={notes}
              onChange={(event) => setNotes(event.target.value)}
              rows={4}
              maxLength={2000}
              className="mt-2 block w-full rounded-xl border border-slate-300 bg-white p-3 text-sm text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-200"
              placeholder="Example: I received a message claiming to be from my bank and was asked to verify my account."
            />
            <h4 className="mt-5 text-sm font-semibold text-slate-900">Preview to copy into your own complaint</h4>
            <pre data-testid="rescue-summary" aria-live="polite" className="mt-2 whitespace-pre-wrap break-words rounded-xl bg-slate-100 p-4 text-xs leading-5 text-slate-800">{summary}</pre>
          </div>
        </section>
      ) : (
        <p className="mt-5 text-sm text-slate-600" role="status">Choose one situation above to see the next steps.</p>
      )}
    </main>
  );
}
