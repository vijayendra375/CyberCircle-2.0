/**
 * One-shot intent flag shared between the auth provider and the workspace
 * shell. When the user is signed out on purpose (logout button, account
 * deletion) the shell must not race the caller's own navigation with its
 * "unauthenticated visitor" redirect.
 */
let intentionalSignOut = false;

export function markIntentionalSignOut(): void {
  intentionalSignOut = true;
}

/** Returns true once after an intentional sign-out and resets the flag. */
export function consumeIntentionalSignOut(): boolean {
  const value = intentionalSignOut;
  intentionalSignOut = false;
  return value;
}
