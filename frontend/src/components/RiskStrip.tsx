import { memo } from "react";
import type { RiskLevel, Route } from "../api";
import { LEVEL_LABELS, LEVELS } from "../lib/risk";
import styles from "./RiskStrip.module.css";

interface Props {
  route: Route;
  scaleMinutes: number;
  hour: number;
}

/** The drive as a bar of time, coloured by the weather met along the way. */
export function RiskStrip({ route, scaleMinutes, hour }: Props) {
  const width = (route.minutes / scaleMinutes) * 100;
  const truck = Math.min(100, ((hour * 60) / route.minutes) * 100);
  return (
    <span className={styles.strip} style={{ width: `${width}%` }}>
      <Bar route={route} />
      <span className={styles.truck} style={{ left: `${truck}%` }} />
    </span>
  );
}

const Bar = memo(function Bar({ route }: { route: Route }) {
  const { checkpoints } = route;
  const start = checkpoints[0]!.eta;
  const duration = checkpoints.at(-1)!.eta - start;

  // Each checkpoint speaks for the time halfway to its neighbours.
  const runs: { level: RiskLevel; from: number; to: number }[] = [];
  checkpoints.forEach((checkpoint, i) => {
    const next = checkpoints[i + 1];
    const to = next ? (checkpoint.eta + next.eta) / 2 - start : duration;
    const last = runs.at(-1);
    if (last?.level === checkpoint.level) last.to = to;
    else runs.push({ level: checkpoint.level, from: last?.to ?? 0, to });
  });

  const label = LEVELS.filter((level) => route.miles_by_level[level] > 0)
    .map((level) => `${LEVEL_LABELS[level]} for ${route.miles_by_level[level]} miles`)
    .join(", ");
  return (
    <svg
      className={styles.bar}
      viewBox={`0 0 ${duration} 1`}
      preserveAspectRatio="none"
      role="img"
      aria-label={label}
    >
      {runs.map(({ level, from, to }) => (
        <rect key={from} x={from} width={to - from} height="1" fill={`var(--risk-${level})`} />
      ))}
    </svg>
  );
});

export function StripAxis({ minutes }: { minutes: number }) {
  const hours = minutes / 60;
  const every = [1, 2, 3, 6, 12, 24].find((step) => hours / step <= 7) ?? 24;
  const ticks = Array.from({ length: Math.floor(hours / every) + 1 }, (_, i) => i * every);
  return (
    <div className={styles.axis} aria-hidden="true">
      {ticks.map((tick) => (
        <span key={tick} style={{ left: `${(tick / hours) * 100}%` }}>
          {tick === 0 ? "Start" : `${tick} h`}
        </span>
      ))}
    </div>
  );
}
