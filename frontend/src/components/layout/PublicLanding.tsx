import Link from "next/link";

export function PublicLanding() {
  return (
    <main className="min-h-screen bg-slate-950 text-white">
      <header className="mx-auto flex w-full max-w-6xl items-center justify-between gap-4 px-4 py-5 sm:px-6">
        <Link href="/" className="flex items-center gap-3 rounded-lg focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-white">
          <span aria-hidden="true" className="flex h-10 w-10 items-center justify-center rounded-xl bg-blue-600 text-lg font-black">C</span>
          <span>
            <span className="block text-base font-bold tracking-tight">CyberCircle 2.0</span>
            <span className="block text-xs text-slate-300">Student digital safety</span>
          </span>
        </Link>
        <nav aria-label="Account" className="flex items-center gap-2">
          <Link href="/login" className="rounded-lg px-3 py-2 text-sm font-semibold text-slate-200 underline-offset-4 hover:underline focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white">Sign in</Link>
          <Link href="/register" className="rounded-lg bg-white px-3 py-2 text-sm font-semibold text-slate-950 hover:bg-slate-200 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white">Create account</Link>
        </nav>
      </header>

      <section className="mx-auto grid w-full max-w-6xl gap-10 px-4 pb-16 pt-12 sm:px-6 lg:grid-cols-[1.1fr_0.9fr] lg:items-center lg:pb-24 lg:pt-20">
        <div>
          <p className="text-sm font-bold uppercase tracking-[0.18em] text-blue-300">Spot the warning signs</p>
          <h1 className="mt-4 max-w-3xl text-4xl font-black leading-tight tracking-tight sm:text-5xl lg:text-6xl">
            Pause before you trust a message or link.
          </h1>
          <p className="mt-5 max-w-2xl text-base leading-7 text-slate-300 sm:text-lg">
            Understand common scam tactics, inspect suspicious wording and URLs, and learn practical ways to stay safer online.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link href="/demo" className="inline-flex min-h-12 items-center rounded-xl bg-blue-600 px-5 py-3 text-sm font-bold text-white hover:bg-blue-500 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white">
              Try a free demo scan
            </Link>
            <Link href="/rescue" className="inline-flex min-h-12 items-center rounded-xl border border-slate-500 px-5 py-3 text-sm font-bold text-white hover:bg-slate-800 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white">
              Need help after a scam?
            </Link>
          </div>
          <p className="mt-4 text-xs leading-5 text-slate-400">No account is needed for the demo scanner or Scam Rescue guidance.</p>
        </div>

        <div className="rounded-3xl border border-slate-700 bg-slate-900 p-5 shadow-2xl sm:p-7">
          <div className="flex items-center justify-between gap-3">
            <span className="text-sm font-semibold text-slate-200">How CyberCircle helps</span>
            <span className="rounded-full bg-blue-950 px-3 py-1 text-xs font-semibold text-blue-200">Educational tool</span>
          </div>
          <ol className="mt-6 space-y-5">
            <li className="flex gap-4">
              <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-blue-500/20 text-sm font-bold text-blue-200">1</span>
              <div><h2 className="font-semibold text-white">Inspect the request</h2><p className="mt-1 text-sm leading-6 text-slate-300">Look for impersonation, urgency, requests for secrets, payment pressure and suspicious links.</p></div>
            </li>
            <li className="flex gap-4">
              <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-blue-500/20 text-sm font-bold text-blue-200">2</span>
              <div><h2 className="font-semibold text-white">Understand the warning signs</h2><p className="mt-1 text-sm leading-6 text-slate-300">Review explainable findings and practical recommendations instead of relying on a score alone.</p></div>
            </li>
            <li className="flex gap-4">
              <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-blue-500/20 text-sm font-bold text-blue-200">3</span>
              <div><h2 className="font-semibold text-white">Choose a safer next step</h2><p className="mt-1 text-sm leading-6 text-slate-300">Verify through official channels, protect your accounts, and report suspected cybercrime.</p></div>
            </li>
          </ol>
        </div>
      </section>

      <section className="border-y border-slate-800 bg-slate-900/70">
        <div className="mx-auto grid w-full max-w-6xl gap-8 px-4 py-10 sm:px-6 md:grid-cols-3">
          <div><h2 className="font-bold text-white">Message and link analysis</h2><p className="mt-2 text-sm leading-6 text-slate-300">Deterministic rules highlight patterns in text and URL strings. Submitted links are not opened or fetched.</p></div>
          <div><h2 className="font-bold text-white">Scam Rescue</h2><p className="mt-2 text-sm leading-6 text-slate-300">Guided next steps for suspicious clicks, payments, shared credentials and unfamiliar app installs.</p></div>
          <div><h2 className="font-bold text-white">Learn safer habits</h2><p className="mt-2 text-sm leading-6 text-slate-300">Build practical awareness of social engineering and common digital-safety risks.</p></div>
        </div>
      </section>

      <footer className="mx-auto flex w-full max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-7 text-xs text-slate-400 sm:px-6">
        <span>CyberCircle 2.0 · Spot the warning signs. Understand the risk. Stay safer online.</span>
        <span>A low score is not proof that a message or website is safe.</span>
      </footer>
    </main>
  );
}
