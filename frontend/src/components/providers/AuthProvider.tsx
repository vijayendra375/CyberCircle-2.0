"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";

import { api, errorMessage, isApiError, setCsrfToken } from "@/lib/api";
import { consumeIntentionalSignOut, markIntentionalSignOut } from "@/lib/session";
import type {
  AuthResponse,
  LoginInput,
  RegisterInput,
  User,
  VerificationPending,
} from "@/lib/types";

interface AuthContextValue {
  user: User | null;
  /** True until the initial session probe (/auth/me) has finished. */
  loading: boolean;
  /**
   * Human-readable message when the session probe failed for a reason other
   * than "not signed in" (network outage, 5xx). Lets the shell show an honest
   * retry state instead of redirecting to the login page.
   */
  sessionError: string | null;
  login: (input: LoginInput) => Promise<User>;
  register: (input: RegisterInput) => Promise<VerificationPending>;
  verifyEmail: (token: string) => Promise<User>;
  resendVerification: (email: string) => Promise<VerificationPending>;
  logout: () => Promise<void>;
  /** Clears local auth state after the server revoked the session (privacy deletion). */
  clearSession: () => void;
  /** Applies a user object returned by a profile update. */
  updateUser: (user: User) => void;
  /** Re-probes the session; safe to call as a retry after `sessionError`. */
  refreshSession: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

/** 401/403 from /auth/me means "no valid session"; anything else is an error. */
function isUnauthenticatedError(error: unknown): boolean {
  return isApiError(error) && (error.status === 401 || error.status === 403);
}

function isAbort(error: unknown): boolean {
  return error instanceof Error && error.name === "AbortError";
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [sessionError, setSessionError] = useState<string | null>(null);
  const mounted = useRef(true);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  const clearAuthState = useCallback(() => {
    setCsrfToken(null);
    setUser(null);
  }, []);

  /**
   * Apply a successful auth response. Only real local state is touched: the
   * CSRF token stays in memory, never in storage.
   */
  const applyAuth = useCallback((auth: AuthResponse) => {
    // A fresh session supersedes any leftover sign-out intent flag.
    consumeIntentionalSignOut();
    setCsrfToken(auth.csrf_token);
    setUser(auth.user);
    setSessionError(null);
  }, []);

  /** Handle a failed session probe without conflating "signed out" vs "offline". */
  const handleSessionFailure = useCallback(
    (error: unknown) => {
      if (isAbort(error)) return;
      if (isUnauthenticatedError(error)) {
        // Only a real 401/403 clears auth state. Network errors (status 0)
        // and 5xx remain honest errors so the UI can offer a retry.
        clearAuthState();
        setSessionError(null);
        return;
      }
      setSessionError(errorMessage(error));
    },
    [clearAuthState],
  );

  const refreshSession = useCallback(async () => {
    setSessionError(null);
    try {
      const me = await api.auth.me();
      if (mounted.current) applyAuth(me);
    } catch (error) {
      if (mounted.current) handleSessionFailure(error);
    }
  }, [applyAuth, handleSessionFailure]);

  useEffect(() => {
    // Probe the existing session once on start-up. State is only touched in
    // the asynchronous callbacks (never synchronously inside the effect).
    const controller = new AbortController();
    api.auth
      .me(controller.signal)
      .then((me) => {
        if (!controller.signal.aborted) applyAuth(me);
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        handleSessionFailure(error);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [applyAuth, handleSessionFailure]);

  const login = useCallback(
    async (input: LoginInput) => {
      const auth = await api.auth.login(input);
      applyAuth(auth);
      return auth.user;
    },
    [applyAuth],
  );

  const register = useCallback(
    async (input: RegisterInput) => api.auth.register(input),
    [],
  );

  const verifyEmail = useCallback(
    async (token: string) => {
      const auth = await api.auth.verifyEmail(token);
      applyAuth(auth);
      return auth.user;
    },
    [applyAuth],
  );

  const resendVerification = useCallback(
    async (email: string) => api.auth.resendVerification(email),
    [],
  );

  const logout = useCallback(async () => {
    markIntentionalSignOut();
    try {
      await api.auth.logout();
    } catch {
      // Even if the server call fails we still clear the local session state.
    } finally {
      clearAuthState();
      setSessionError(null);
    }
  }, [clearAuthState]);

  const clearSession = useCallback(() => {
    markIntentionalSignOut();
    clearAuthState();
    setSessionError(null);
  }, [clearAuthState]);

  const updateUser = useCallback((next: User) => {
    setUser(next);
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      loading,
      sessionError,
      login,
      register,
      verifyEmail,
      resendVerification,
      logout,
      clearSession,
      updateUser,
      refreshSession,
    }),
    [
      user,
      loading,
      sessionError,
      login,
      register,
      verifyEmail,
      resendVerification,
      logout,
      clearSession,
      updateUser,
      refreshSession,
    ],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used inside <AuthProvider>.");
  }
  return context;
}
