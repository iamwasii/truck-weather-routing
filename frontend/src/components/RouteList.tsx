import type { Plan, RiskLevel, Route } from "../api";
import { formatDuration, formatMiles, formatTime } from "../lib/format";
import { LEVELS } from "../lib/risk";
import { RiskBadge } from "./RiskBadge";
import { RiskStrip, StripAxis } from "./RiskStrip";
import { RoadName } from "./RoadName";
import styles from "./RouteList.module.css";

interface Props {
  plan: Plan;
  selectedId: string;
  hour: number;
  onSelect: (id: string) => void;
}

export function RouteList({ plan, selectedId, hour, onSelect }: Props) {
  // One time scale for every strip, so their lengths compare travel times.
  const longest = Math.max(...plan.routes.map((route) => route.minutes));
  return (
    <fieldset>
      <legend className={styles.legend}>
        {plan.routes.length === 1 ? "1 route found" : `${plan.routes.length} routes`}
      </legend>
      {plan.routes.map((route) => (
        <label key={route.id} className={styles.route}>
          <input
            className="visually-hidden"
            type="radio"
            name="route"
            checked={route.id === selectedId}
            onChange={() => onSelect(route.id)}
          />
          <span className={styles.heading}>
            <span className={styles.number}>{route.id}</span>
            <RoadName name={route.name} />
            {route.id === plan.recommendation.route_id && (
              <span className={styles.recommended}>Recommended</span>
            )}
          </span>
          <span className={styles.facts}>
            <strong>{formatDuration(route.minutes)}</strong>
            <span>{formatMiles(route.miles)}</span>
            <span>arrives {arrival(route)}</span>
          </span>
          <RiskStrip route={route} scaleMinutes={longest} hour={hour} />
          <span className={styles.risk}>
            {exposure(route).map((level) => (
              <span key={level}>
                <RiskBadge level={level} /> {formatMiles(route.miles_by_level[level])}
              </span>
            ))}
            <span className={styles.average}>average risk {route.average_risk.toFixed(1)} of 4</span>
          </span>
        </label>
      ))}
      <StripAxis minutes={longest} />
    </fieldset>
  );
}

function arrival(route: Route): string {
  const last = route.checkpoints.at(-1)!;
  return formatTime(last.eta, last.timezone);
}

/** Levels met on the route, worst first. Low is only worth naming on its own. */
function exposure(route: Route): RiskLevel[] {
  const met = LEVELS.filter((level) => route.miles_by_level[level] > 0).reverse();
  return met.length > 1 ? met.filter((level) => level !== "low") : met;
}
