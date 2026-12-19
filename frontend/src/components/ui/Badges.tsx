"use client";

import { Badge, type BadgeTone } from "@/components/ui/Badge";
import { useI18n } from "@/lib/i18n";
import type { RiskLevel, ScanKind, Severity } from "@/lib/types";

const RISK_TONE: Record<RiskLevel, BadgeTone> = {
  low: "low",
  medium: "medium",
  high: "high",
  critical: "critical",
};

export function RiskBadge({ level }: { level: RiskLevel | null | undefined }) {
  const { t } = useI18n();
  if (!level) {
    return <Badge tone="neutral">{t("risk.unknown")}</Badge>;
  }
  return (
    <Badge tone={RISK_TONE[level]} data-risk-level={level}>
      {t(`risk.${level}`)}
    </Badge>
  );
}

const SEVERITY_TONE: Record<Severity, BadgeTone> = {
  info: "info",
  low: "low",
  medium: "medium",
  high: "critical",
};

export function SeverityBadge({ severity }: { severity: Severity }) {
  const { t } = useI18n();
  return (
    <Badge tone={SEVERITY_TONE[severity]} data-severity={severity}>
      {t(`severity.${severity}`)}
    </Badge>
  );
}

export function KindBadge({ kind }: { kind: ScanKind }) {
  const { t } = useI18n();
  return <Badge tone="brand">{t(`kind.${kind}`)}</Badge>;
}

const ROLES = new Set(["student", "parent", "teacher", "moderator", "admin"]);

/** Returns a translated role label for known roles, else the raw role. */
export function useRoleLabel(): (role: string) => string {
  const { t } = useI18n();
  return (role: string) => {
    if (!ROLES.has(role)) return role;
    return t(`role.${role as "student" | "parent" | "teacher" | "moderator" | "admin"}`);
  };
}
