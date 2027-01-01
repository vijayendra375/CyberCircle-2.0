"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState, type ReactNode, type RefObject } from "react";

import { Icon } from "@/components/layout/icons";
import { PublicLanding } from "@/components/layout/PublicLanding";
import { useRoleLabel } from "@/components/ui/Badges";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { PageLoading } from "@/components/ui/Feedback";
import { useAuth } from "@/components/providers/AuthProvider";
import { useI18n, type TranslationKey } from "@/lib/i18n";
import { isIntentionalSignOut } from "@/lib/session";

interface NavLink {
  href: string;
  labelKey: TranslationKey;
  icon: Parameters<typeof Icon>[0]["name"];
  /** Only shown to moderators and admins (the API enforces roles server-side). */
  moderationOnly?: boolean;
}

const NAV_SECTIONS: Array<{ headingKey: TranslationKey; links: NavLink[] }> = [
  {
    headingKey: "nav.section.overview",
    links: [
      { href: "/", labelKey: "nav.dashboard", icon: "dashboard" },
      { href: "/activity", labelKey: "nav.activity", icon: "activity" },
      { href: "/search", labelKey: "nav.search", icon: "search" },
    ],
  },
  {
    headingKey: "nav.section.scanners",
    // Implemented in Phase 2 — no "Soon" badges on these links anymore.
    links: [
      { href: "/scan/message", labelKey: "nav.scanMessage", icon: "message" },
      { href: "/scan/url", labelKey: "nav.scanUrl", icon: "link" },
      { href: "/scan/compare", labelKey: "nav.compare", icon: "compare" },
    ],
  },
  {
    headingKey: "nav.section.learn",
    // Feature 40 entry point (Safety Assistant) — discoverable next to the
    // Academy; the page integrates with the real backend contract only.
    links: [
      { href: "/academy", labelKey: "nav.academy", icon: "academy" },
      { href: "/assistant", labelKey: "nav.assistant", icon: "assistant" },
    ],
  },
  {
    headingKey: "nav.section.community",
    // CC-004: Community, Threats and Moderation are implemented and live
    // (Phase 5, verified by the E2E suite against the real backend) — the
    // stale "Soon" badges were removed. Only genuinely unavailable modules
    // may ever carry a "not built yet" label.
    links: [
      { href: "/community", labelKey: "nav.community", icon: "community" },
      { href: "/threats", labelKey: "nav.threats", icon: "threats" },
      {
        href: "/moderation",
        labelKey: "nav.moderation",
        icon: "moderation",
        moderationOnly: true,
      },
    ],
  },
  {
    headingKey: "nav.section.account",
    links: [
      { href: "/profile", labelKey: "nav.profile", icon: "profile" },
      { href: "/privacy", labelKey: "nav.privacy", icon: "privacy" },
    ],
  },
];

function isActive(pathname: string, href: string): boolean {
  if (href === "/") return pathname === "/";
  return pathname === href || pathname.startsWith(`${href}/`);
}

function Brand({ compact = false }: { compact?: boolean }) {
  const { t } = useI18n();
  return (
    <Link href="/" className="flex items-center gap-2.5 rounded-lg">
      <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-brand-600 text-white shadow-sm">
        <Icon name="shield" size={20} />
      </span>
      <span className={compact ? "sr-only" : "min-w-0"}>
        <span className="block text-sm font-bold tracking-tight text-slate-900">
          {t("brand.name")}
        </span>
        <span className="block truncate text-[11px] text-slate-500">2.0</span>
      </span>
    </Link>
  );
}

function SidebarContent({ onNavigate }: { onNavigate?: () => void }) {
  const { t } = useI18n();
  const { user } = useAuth();
  const pathname = usePathnameSafe();
  const canModerate = user?.role === "moderator" || user?.role === "admin";
  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between px-4 py-5">
        <Brand />
        {onNavigate ? (
          <button
            type="button"
            onClick={onNavigate}
            aria-label={t("nav.closeMenu")}
            className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 hover:text-slate-900 lg:hidden"
          >
            <Icon name="close" />
          </button>
        ) : null}
      </div>
      <nav aria-label={t("nav.primary")} className="flex-1 space-y-5 overflow-y-auto px-3 pb-4">
        {NAV_SECTIONS.map((section) => (
          <div key={section.headingKey}>
            {/* slate-500 (not slate-400): muted section labels must still
                meet WCAG AA contrast on white (axe color-contrast). */}
            <p className="px-2 pb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
              {t(section.headingKey)}
            </p>
            <ul className="space-y-0.5">
              {section.links
                .filter((link) => !link.moderationOnly || canModerate)
                .map((link) => {
                const active = isActive(pathname, link.href);
                return (
                  <li key={link.href}>
                    <Link
                      href={link.href}
                      onClick={onNavigate}
                      aria-current={active ? "page" : undefined}
                      className={`group flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm transition-colors ${
                        active
                          ? "bg-brand-50 font-semibold text-brand-800"
                          : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                      }`}
                    >
                      <span className={active ? "text-brand-700" : "text-slate-400 group-hover:text-slate-600"}>
                        <Icon name={link.icon} size={17} />
                      </span>
                      <span className="flex-1 truncate">{t(link.labelKey)}</span>
                    </Link>
                  </li>
                );
              })}
            </ul>
          </div>
        ))}
      </nav>
      <div className="border-t border-slate-200 px-4 py-3">
        <p className="text-[11px] leading-relaxed text-slate-500">{t("brand.demoNote")}</p>
      </div>
    </div>
  );
}

function usePathnameSafe(): string {
  return usePathname() ?? "/";
}

function TopBar({
  onOpenMenu,
  menuOpen,
  menuButtonRef,
}: {
  onOpenMenu: () => void;
  menuOpen: boolean;
  menuButtonRef: RefObject<HTMLButtonElement | null>;
}) {
  const { t } = useI18n();
  const { user, logout } = useAuth();
  const roleLabel = useRoleLabel();
  const router = useRouter();
  const [signingOut, setSigningOut] = useState(false);
  const mountedRef = useRef(true);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  const handleLogout = async () => {
    if (signingOut) return;
    setSigningOut(true);
    try {
      await logout();
    } finally {
      // The provider clears local state in its own finally; navigation is
      // owned here so the shell's unauthenticated redirect never races it.
      router.replace("/login");
      if (mountedRef.current) setSigningOut(false);
    }
  };

  return (
    <header className="sticky top-0 z-30 flex h-16 items-center gap-3 border-b border-slate-200 bg-white/90 px-4 backdrop-blur sm:px-6">
      <button
        ref={menuButtonRef}
        type="button"
        onClick={onOpenMenu}
        aria-label={t("nav.openMenu")}
        aria-expanded={menuOpen}
        aria-controls="mobile-nav-drawer"
        className="rounded-lg p-2 text-slate-600 hover:bg-slate-100 lg:hidden"
      >
        <Icon name="menu" size={20} />
      </button>
      <div className="min-w-0 flex-1 lg:hidden">
        <span className="text-sm font-bold text-slate-900">{t("brand.name")}</span>
      </div>
      <div className="hidden min-w-0 flex-1 lg:block" />
      <div className="flex items-center gap-2 sm:gap-3">
        {/* English-only product (D-024): no language selection control. */}
        {user ? (
          <div className="hidden items-center gap-2 md:flex">
            <div className="text-right leading-tight">
              <p className="max-w-[140px] truncate text-sm font-medium text-slate-800">
                {user.display_name}
              </p>
              <p className="text-[11px] text-slate-500">{roleLabel(user.role)}</p>
            </div>
          </div>
        ) : null}
        <button
          type="button"
          onClick={() => void handleLogout()}
          disabled={signingOut}
          aria-label={t("topbar.signOut")}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-60"
        >
          <Icon name="logout" size={15} />
          <span className="hidden sm:inline">
            {signingOut ? t("topbar.signingOut") : t("topbar.signOut")}
          </span>
        </button>
      </div>
    </header>
  );
}

const FOCUSABLE_SELECTOR = [
  "a[href]",
  "button:not([disabled])",
  "textarea:not([disabled])",
  "input:not([disabled])",
  "select:not([disabled])",
  '[tabindex]:not([tabindex="-1"])',
].join(", ");

export function WorkspaceShell({ children }: { children: ReactNode }) {
  const { t } = useI18n();
  const { user, loading, sessionError, refreshSession } = useAuth();
  const [menuOpen, setMenuOpen] = useState(false);
  const [retryingSession, setRetryingSession] = useState(false);
  const pathname = usePathnameSafe();
  const menuButtonRef = useRef<HTMLButtonElement>(null);
  const drawerRef = useRef<HTMLElement>(null);

  // Mobile drawer: Escape closes, Tab is trapped inside, and focus returns to
  // the menu button when the drawer closes.
  useEffect(() => {
    if (!menuOpen) return;
    const drawer = drawerRef.current;
    const focusables = (): HTMLElement[] => {
      if (!drawer) return [];
      return Array.from(drawer.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR)).filter(
        (element) => !element.hasAttribute("hidden") && element.getAttribute("aria-hidden") !== "true",
      );
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        setMenuOpen(false);
        return;
      }
      if (event.key !== "Tab") return;
      const items = focusables();
      if (items.length === 0) {
        event.preventDefault();
        drawer?.focus();
        return;
      }
      const first = items[0];
      const last = items[items.length - 1];
      if (!first || !last) {
        event.preventDefault();
        drawer?.focus();
        return;
      }
      const active = document.activeElement;
      if (!drawer || !drawer.contains(active)) {
        event.preventDefault();
        (event.shiftKey ? last : first).focus();
      } else if (event.shiftKey && active === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && active === last) {
        event.preventDefault();
        first.focus();
      }
    };
    document.addEventListener("keydown", onKeyDown);
    (focusables()[0] ?? drawer)?.focus();
    // Capture the trigger node now: refs may point elsewhere by cleanup time.
    const trigger = menuButtonRef.current;
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      if (trigger && trigger.isConnected) trigger.focus();
    };
  }, [menuOpen]);

  // Redirect unauthenticated visitors to the sign-in page (the API remains
  // the real access control; this is only navigation UX). A deliberate
  // sign-out (logout button, privacy deletion) handles its own navigation;
  // the intent flag is a sticky peek, cleared only by a fresh session.
  useEffect(() => {
    if (!loading && !user && !sessionError && pathname !== "/" && !isIntentionalSignOut()) {
      const next = encodeURIComponent(pathname || "/");
      window.location.replace(`/login?next=${next}`);
    }
  }, [loading, user, pathname, sessionError]);

  // The root route is public. Render it immediately while session restoration
  // runs in the background; an authenticated session replaces it with the
  // dashboard as soon as the provider resolves. This avoids trapping first-time
  // visitors on a session spinner before they can reach the public demo.
  if (pathname === "/" && !user) {
    return <PublicLanding />;
  }

  if (loading) {
    return (
      <main className="flex min-h-screen items-center justify-center p-6">
        <PageLoading label={t("auth.sessionChecking")} />
      </main>
    );
  }

  if (!user && sessionError) {
    const retry = async () => {
      setRetryingSession(true);
      try {
        await refreshSession();
      } finally {
        setRetryingSession(false);
      }
    };
    return (
      <main className="flex min-h-screen items-center justify-center p-6">
        <Card className="w-full max-w-md text-center">
          <h1 className="text-lg font-semibold text-slate-900">{t("common.errorTitle")}</h1>
          <Alert tone="error" className="mt-3 text-left">
            {sessionError}
          </Alert>
          <Button
            type="button"
            variant="primary"
            className="mt-4"
            loading={retryingSession}
            disabled={retryingSession}
            onClick={() => void retry()}
          >
            {t("common.retry")}
          </Button>
        </Card>
      </main>
    );
  }

  if (!user) {
    return (
      <main className="flex min-h-screen items-center justify-center p-6">
        <PageLoading label={t("auth.sessionChecking")} />
      </main>
    );
  }

  return (
    <div className="flex min-h-screen bg-slate-50">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[60] focus:rounded-lg focus:bg-white focus:px-4 focus:py-2 focus:text-sm focus:shadow"
      >
        {t("nav.skipToContent")}
      </a>

      {/* Desktop sidebar */}
      <aside
        aria-label={t("nav.primary")}
        className="sticky top-0 hidden h-screen w-64 shrink-0 border-r border-slate-200 bg-white lg:block"
      >
        <SidebarContent />
      </aside>

      {/* Mobile drawer */}
      {menuOpen ? (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div
            className="absolute inset-0 bg-slate-900/40"
            onClick={() => setMenuOpen(false)}
            aria-hidden="true"
          />
          <aside
            ref={drawerRef}
            id="mobile-nav-drawer"
            role="dialog"
            aria-modal="true"
            aria-label={t("nav.primary")}
            tabIndex={-1}
            className="absolute inset-y-0 left-0 w-72 max-w-[85vw] bg-white shadow-xl focus:outline-none"
          >
            <SidebarContent onNavigate={() => setMenuOpen(false)} />
          </aside>
        </div>
      ) : null}

      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar
          onOpenMenu={() => setMenuOpen(true)}
          menuOpen={menuOpen}
          menuButtonRef={menuButtonRef}
        />
        <main id="main-content" className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
          {children}
        </main>
        <footer className="border-t border-slate-200 px-4 py-4 text-center text-xs text-slate-500 sm:px-6">
          {t("brand.tagline")}
        </footer>
      </div>
    </div>
  );
}
