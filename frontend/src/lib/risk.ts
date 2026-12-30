import type { Condition, Limits, RiskLevel } from "../api";

export const LEVELS: RiskLevel[] = ["low", "moderate", "high", "severe", "no_travel"];

export const LEVEL_LABELS: Record<RiskLevel, string> = {
  low: "Low",
  moderate: "Moderate",
  high: "High",
  severe: "Severe",
  no_travel: "No Travel",
};

export type Rgb = [number, number, number];

/** Also defined as CSS variables in styles/global.css. */
export const LEVEL_COLORS: Record<RiskLevel, Rgb> = {
  low: [47, 159, 184],
  moderate: [242, 193, 46],
  high: [236, 112, 20],
  severe: [196, 22, 28],
  no_travel: [74, 20, 134],
};

/**
 * Where a value sits on the risk scale: 0-1 within Low, 1-2 within Moderate, up
 * to 4-5 within No Travel. The heatmap colours by this, so wind, rain and snow
 * share one scale and colours change exactly where the risk level does. A band
 * closed by the load rules is skipped.
 */
export function riskPosition(value: number, limits: Limits): number {
  let band = 0;
  while (band < limits.length && value >= limits[band]!) band++;
  const lower = limits[band - 1] ?? 0;
  const upper = limits[band] ?? lower * 1.5;
  return band + Math.min(1, (value - lower) / (upper - lower));
}

const formatLimit = (limit: number) => (limit < 1 ? limit.toFixed(2) : String(limit));

export const UNITS: Record<Condition, string> = { wind: "mph", rain: "in/hr", snow: "in/hr" };

/** The range of values in a level, or null when the load rules leave it empty. */
export function bandRange(level: RiskLevel, limits: Limits): string | null {
  const band = LEVELS.indexOf(level);
  const lower = limits[band - 1];
  const upper = limits[band];
  if (lower === undefined) return `under ${formatLimit(limits[0])}`;
  if (upper === undefined) return `${formatLimit(lower)}+`;
  return lower === upper ? null : `${formatLimit(lower)}–${formatLimit(upper)}`;
}
