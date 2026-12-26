"use client";

import { Badge } from "@/components/ui/Badge";
import { useI18n, type TranslationKey } from "@/lib/i18n";
import type { ThreatSourceState } from "@/lib/community-api";

/**
 * True source-state badge (feature 39 A4). The state comes from the
 * backend; this component never implies "live" when the backend says
 * sample, cached or unavailable.
 */
const TONE: Record<ThreatSourceState, "low" | "info" | "medium" | "neutral"> = {
  live: "low",
  cached: "info",
  sample: "medium",
  unavailable: "neutral",
};

const LABEL_KEY: Record<ThreatSourceState, TranslationKey> = {
  live: "threats.stateLive",
  cached: "threats.stateCached",
  sample: "threats.stateSample",
  unavailable: "threats.stateUnavailable",
};

const NOTE_KEY: Record<ThreatSourceState, TranslationKey> = {
  live: "threats.stateLiveNote",
  cached: "threats.stateCachedNote",
  sample: "threats.stateSampleNote",
  unavailable: "threats.stateUnavailableNote",
};

export function SourceStateBadge({ state }: { state: ThreatSourceState }) {
  const { t } = useI18n();
  return (
    <span className="inline-flex items-center gap-1.5">
      <Badge tone={TONE[state]}>{t(LABEL_KEY[state])}</Badge>
      <span className="text-xs text-slate-500">{t(NOTE_KEY[state])}</span>
    </span>
  );
}

export { LABEL_KEY as THREAT_STATE_LABEL_KEY, NOTE_KEY as THREAT_STATE_NOTE_KEY };