import { memo } from "react";
import type { Route } from "../api";
import { formatReading, formatTime } from "../lib/format";
import styles from "./CheckpointTable.module.css";
import { RiskBadge } from "./RiskBadge";

interface Props {
  route: Route;
  intervalMiles: number;
  weatherEveryMiles: number;
  focused: number | null;
  onFocus: (index: number | null) => void;
}

export const CheckpointTable = memo(function CheckpointTable({
  route,
  intervalMiles,
  weatherEveryMiles,
  focused,
  onFocus,
}: Props) {
  return (
    <section>
      <h2 className={styles.title}>Checkpoints on route {route.id}</h2>
      {weatherEveryMiles > intervalMiles && (
        <p className={styles.note}>
          This trip is too long to look up every checkpoint. Forecasts are {weatherEveryMiles} miles
          apart, and checkpoints between them are estimated from both sides.
        </p>
      )}
      <table className={styles.table} onMouseLeave={() => onFocus(null)}>
        <thead>
          <tr>
            <th scope="col">Mile</th>
            <th scope="col">
              Arrive <span>local time</span>
            </th>
            <th scope="col">
              Wind <span>mph</span>
            </th>
            <th scope="col">
              Rain <span>in/hr</span>
            </th>
            <th scope="col">
              Snow <span>in/hr</span>
            </th>
            <th scope="col">Risk</th>
          </tr>
        </thead>
        <tbody>
          {route.checkpoints.map((checkpoint, index) => (
            <tr
              key={checkpoint.mile}
              className={index === focused ? styles.focused : undefined}
              onMouseEnter={() => onFocus(index)}
            >
              <th scope="row">
                <button type="button" onClick={() => onFocus(index)}>
                  {Math.round(checkpoint.mile)}
                  <span className="visually-hidden">, show on map</span>
                </button>
              </th>
              <td>{formatTime(checkpoint.eta, checkpoint.timezone, false)}</td>
              <td>{formatReading(checkpoint.wind_mph, 0)}</td>
              <td>{amount(checkpoint.rain_in_hr)}</td>
              <td>{amount(checkpoint.snow_in_hr)}</td>
              <td>
                <RiskBadge level={checkpoint.level} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
});

const amount = (rate: number) => (rate === 0 ? "0" : formatReading(rate, 2));
