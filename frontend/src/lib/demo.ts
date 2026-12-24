/**
 * Synthetic demo credentials that exist only in the local seeded database.
 * They are displayed on the sign-in page to make the demo easy to explore.
 */
export interface DemoAccount {
  roleKey: "auth.demoStudent" | "auth.demoParent" | "auth.demoModerator";
  email: string;
  password: string;
}

export const DEMO_ACCOUNTS: DemoAccount[] = [
  {
    roleKey: "auth.demoStudent",
    email: "student@demo.cybercircle.example",
    password: "DemoStudent!2026",
  },
  {
    roleKey: "auth.demoParent",
    email: "parent@demo.cybercircle.example",
    password: "DemoParent!2026",
  },
  {
    roleKey: "auth.demoModerator",
    email: "moderator@demo.cybercircle.example",
    password: "DemoModerator!2026",
  },
];

/** Only allow internal, single-slash redirect targets. */
export function safeNextPath(value: string | null | undefined): string {
  if (!value) return "/";
  if (!value.startsWith("/") || value.startsWith("//") || value.startsWith("/\\")) return "/";
  return value;
}

/**
 * Demo credentials are shown on the sign-in page ONLY when the deployment
 * explicitly opts in (NEXT_PUBLIC_DEMO_MODE === "true", inlined at build
 * time). Real deployments leave it unset so no credentials are advertised.
 */
export function demoModeEnabled(): boolean {
  return process.env.NEXT_PUBLIC_DEMO_MODE === "true";
}
