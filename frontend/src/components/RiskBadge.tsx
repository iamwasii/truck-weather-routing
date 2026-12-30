import type { RiskLevel } from "../api";
import { LEVEL_LABELS } from "../lib/risk";
import styles from "./RiskBadge.module.css";

export function RiskBadge({ level }: { level: RiskLevel }) {
  return (
    <span className={styles.badge}>
      <span className={styles.dot} style={{ background: `var(--risk-${level})` }} />
      {LEVEL_LABELS[level]}
    </span>
  );
}
