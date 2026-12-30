import type { Checkpoint } from "../api";
import { formatNumber, formatReading, formatTime } from "../lib/format";
import styles from "./CheckpointPopup.module.css";
import { RiskBadge } from "./RiskBadge";

export function CheckpointPopup({ checkpoint, loadLb }: { checkpoint: Checkpoint; loadLb: number }) {
  const { causes } = checkpoint;
  return (
    <div className={styles.popup}>
      <p className={styles.time}>{formatTime(checkpoint.eta, checkpoint.timezone)}</p>
      <p className={styles.mile}>Mile {Math.round(checkpoint.mile)}</p>
      <p>
        <RiskBadge level={checkpoint.level} />
        {causes.length > 0 && ` from ${causes.join(" and ")}`}
      </p>
      {checkpoint.raised_by_load && <p>Raised by the {formatNumber(loadLb)} lb load</p>}
      <dl>
        <dt>Wind</dt>
        <dd>
          {formatReading(checkpoint.wind_mph, 0)} mph, gusts {formatReading(checkpoint.gust_mph, 0)}
        </dd>
        <dt>Rain</dt>
        <dd>{formatReading(checkpoint.rain_in_hr, 2)} in/hr</dd>
        <dt>Snow</dt>
        <dd>{formatReading(checkpoint.snow_in_hr, 2)} in/hr</dd>
      </dl>
    </div>
  );
}
