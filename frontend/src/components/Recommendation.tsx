import type { Plan } from "../api";
import { explain } from "../lib/explain";
import styles from "./Recommendation.module.css";

export function Recommendation({ plan }: { plan: Plan }) {
  const { headline, reason } = explain(plan);
  const stop = plan.recommendation.route_id === null;
  return (
    <section className={stop ? styles.stop : styles.go} role="status">
      <h2 className={styles.headline}>{headline}</h2>
      <p>{reason}</p>
    </section>
  );
}
