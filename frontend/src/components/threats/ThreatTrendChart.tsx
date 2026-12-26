"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

export interface ThreatTrendDatum {
  category: string;
  count: number;
}

/**
 * Category trend chart, loaded lazily (client-only) so the recharts bundle
 * is not part of the initial threats route payload.
 */
export function ThreatTrendChart({
  data,
  label,
}: {
  data: ThreatTrendDatum[];
  label: string;
}) {
  return (
    <div className="h-56 w-full" role="img" aria-label={label}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 8, right: 8, bottom: 8, left: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
          <XAxis
            dataKey="category"
            tick={{ fontSize: 11 }}
            tickFormatter={(value: string) => value.replace(/_/g, " ")}
          />
          <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
          <Tooltip />
          <Bar dataKey="count" fill="#2563eb" radius={[4, 4, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
