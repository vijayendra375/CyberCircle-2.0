"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { useI18n } from "@/lib/i18n";
import { formatDayBucket } from "@/lib/format";
import type { RiskDistribution, RiskLevel, WeeklyPoint } from "@/lib/types";

interface TooltipEntry {
  value?: unknown;
  payload?: Record<string, unknown>;
}

interface ChartTooltipProps {
  active?: boolean;
  payload?: ReadonlyArray<TooltipEntry>;
  label?: string | number;
}

function WeeklyTooltip({ active, payload, label }: ChartTooltipProps) {
  const { t } = useI18n();
  if (!active || !payload || payload.length === 0) return null;
  const count = Number(payload[0]?.value ?? 0);
  return (
    <div className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs shadow-sm">
      <p className="font-semibold text-slate-700">{String(label ?? "")}</p>
      <p className="text-slate-600">{t("dash.chart.count", { count })}</p>
    </div>
  );
}

/** Weekly scan counts as vertical bars (UTC day buckets, last 7 days). */
export function WeeklyActivityChart({ data }: { data: WeeklyPoint[] }) {
  const { t } = useI18n();
  const chartData = data.map((point) => ({
    date: point.date,
    label: formatDayBucket(point.date),
    count: point.count,
  }));

  return (
    // The accessible name lives on the wrapper (role="img" permits
    // aria-label). It must NOT be set on <Bar>: recharts forwards it onto
    // every rendered <path> rectangle, where aria-label is prohibited
    // without a valid role (axe aria-prohibited-attr).
    <div
      className="h-[220px] w-full"
      role="img"
      aria-label={`${t("dash.chart.weeklyTitle")} — ${t("dash.chart.weeklySubtitle")}`}
      data-testid="weekly-activity-chart"
    >
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={chartData} margin={{ top: 8, right: 8, left: -16, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
          <XAxis
            dataKey="label"
            tickLine={false}
            axisLine={false}
            tick={{ fontSize: 11, fill: "#64748b" }}
            interval={0}
          />
          <YAxis
            allowDecimals={false}
            tickLine={false}
            axisLine={false}
            tick={{ fontSize: 11, fill: "#64748b" }}
            width={34}
          />
          <Tooltip cursor={{ fill: "#f1f5f9" }} content={<WeeklyTooltip />} />
          <Bar
            dataKey="count"
            fill="#1a68d8"
            radius={[6, 6, 0, 0]}
            maxBarSize={36}
            isAnimationActive={false}
          />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

const RISK_ORDER: RiskLevel[] = ["low", "medium", "high", "critical"];
const RISK_COLORS: Record<RiskLevel, string> = {
  low: "#059669",
  medium: "#d97706",
  high: "#ea580c",
  critical: "#dc2626",
};

function RiskTooltip({ active, payload }: ChartTooltipProps) {
  const { t } = useI18n();
  if (!active || !payload || payload.length === 0) return null;
  const entry = payload[0]?.payload as
    | { name?: string; level?: RiskLevel; value?: number }
    | undefined;
  if (!entry || !entry.level) return null;
  return (
    <div className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs shadow-sm">
      <p className="font-semibold text-slate-700">{t(`risk.${entry.level}`)}</p>
      <p className="text-slate-600">{t("dash.chart.count", { count: entry.value ?? 0 })}</p>
    </div>
  );
}

/** Risk-level mix over the last 30 days as a donut plus a legend with counts. */
export function RiskMixChart({ distribution }: { distribution: RiskDistribution }) {
  const { t } = useI18n();
  const total = RISK_ORDER.reduce((sum, level) => sum + distribution[level], 0);

  if (total === 0) {
    return (
      <div
        className="flex h-[220px] items-center justify-center rounded-xl border border-dashed border-slate-200 bg-slate-50/60 px-6 text-center text-sm text-slate-500"
        data-testid="risk-mix-empty"
      >
        {t("dash.chart.riskEmpty")}
      </div>
    );
  }

  const data = RISK_ORDER.filter((level) => distribution[level] > 0).map((level) => ({
    name: t(`risk.${level}`),
    level,
    value: distribution[level],
    color: RISK_COLORS[level],
  }));

  return (
    <div data-testid="risk-mix-chart">
      <div className="h-[170px] w-full">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={data}
              dataKey="value"
              nameKey="name"
              innerRadius={48}
              outerRadius={72}
              paddingAngle={2}
              stroke="none"
              isAnimationActive={false}
            >
              {data.map((entry) => (
                <Cell key={entry.level} fill={entry.color} />
              ))}
            </Pie>
            <Tooltip content={<RiskTooltip />} />
          </PieChart>
        </ResponsiveContainer>
      </div>
      <ul className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1.5 text-xs">
        {RISK_ORDER.map((level) => (
          <li key={level} className="flex items-center justify-between gap-2">
            <span className="flex items-center gap-1.5 text-slate-600">
              <span
                aria-hidden="true"
                className="h-2.5 w-2.5 rounded-full"
                style={{ backgroundColor: RISK_COLORS[level] }}
              />
              {t(`risk.${level}`)}
            </span>
            <span className="font-semibold text-slate-800" data-risk-count={level}>
              {distribution[level]}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}
