import type { Checkpoint } from "../api";
import { formatNumber, formatTime } from "../lib/format";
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
          {Math.round(checkpoint.wind_mph)} mph, gusts {Math.round(checkpoint.gust_mph)}
        </dd>
        <dt>Rain</dt>
        <dd>{checkpoint.rain_in_hr.toFixed(2)} in/hr</dd>
        <dt>Snow</dt>
        <dd>{checkpoint.snow_in_hr.toFixed(2)} in/hr</dd>
      </dl>
    </div>
  );
}
