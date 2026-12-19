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
