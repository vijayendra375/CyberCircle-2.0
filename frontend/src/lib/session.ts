/**
 * Intent flag shared between the auth provider and the workspace shell. When
 * the user is signed out on purpose (logout button, account deletion) the
 * shell must not race the caller's own navigation with its
 * "unauthenticated visitor" redirect.
 *
 * The flag is sticky until a NEW session is applied (`consumeIntentionalSignOut`
 * is only called from applyAuth). That makes it safe under React StrictMode
 * double-effects and repeated renders: the shell peeks with
 * `isIntentionalSignOut()` and the caller owns the navigation.
 */
let intentionalSignOut = false;

export function markIntentionalSignOut(): void {
  intentionalSignOut = true;
}

/** Non-consuming peek used by redirect guards. */
export function isIntentionalSignOut(): boolean {
  return intentionalSignOut;
}

/** Returns true once after an intentional sign-out and resets the flag. */
export function consumeIntentionalSignOut(): boolean {
  const value = intentionalSignOut;
  intentionalSignOut = false;
  return value;
}
