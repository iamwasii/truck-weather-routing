import type { Plan, Route } from "../api";
import { formatDuration, formatMiles } from "./format";

export interface Explanation {
  headline: string;
  reason: string;
}

/** Says which route to take, and what decided it. */
export function explain({ routes, recommendation }: Plan): Explanation {
  const byId = (id: string | undefined) => routes.find((route) => route.id === id);
  const best = byId(recommendation.ranking[0])!;
  const runnerUp = byId(recommendation.ranking[1]);

  if (recommendation.route_id === null) {
    return {
      headline: "Don't leave at this time",
      reason:
        routes.length > 1
          ? `Every route runs into No Travel weather. Route ${best.id} has the least, ${formatMiles(best.miles_by_level.no_travel)}. Try another departure time.`
          : "The only route runs into No Travel weather. Try another departure time.",
    };
  }

  const headline = `Take route ${best.id}`;
  if (!runnerUp) return { headline, reason: "It's the only route found for this trip." };

  const reason = decidingReason(best, runnerUp, recommendation.decided_by);
  return { headline, reason: [reason, ...costInTime(best, runnerUp, routes)].join(" ") };
}

/** What the recommendation costs against the fastest route, when that is another one. */
function costInTime(best: Route, runnerUp: Route, routes: Route[]): string[] {
  const fastest = routes.reduce((a, b) => (b.minutes < a.minutes ? b : a));
  if (fastest.minutes >= best.minutes) return [];
  const extra = formatDuration(best.minutes - fastest.minutes);
  // The runner-up's No Travel miles are already in the reason.
  if (fastest !== runnerUp && fastest.miles_by_level.no_travel > 0) {
    return [
      `Route ${fastest.id} is ${extra} faster but runs into No Travel weather for ${formatMiles(fastest.miles_by_level.no_travel)}.`,
    ];
  }
  return [`It takes ${extra} longer than route ${fastest.id}.`];
}

function decidingReason(
  best: Route,
  other: Route,
  decidedBy: Plan["recommendation"]["decided_by"],
): string {
  switch (decidedBy) {
    case "no_travel_miles":
      return `It avoids the No Travel weather that route ${other.id} runs into for ${formatMiles(other.miles_by_level.no_travel)}.`;
    case "severe_miles":
      return `It has the fewest Severe miles: ${best.miles_by_level.severe}, against ${other.miles_by_level.severe} on route ${other.id}.`;
    case "high_miles":
      return `It has the fewest High miles: ${best.miles_by_level.high}, against ${other.miles_by_level.high} on route ${other.id}.`;
    case "average_risk":
      return `It has the lowest average risk: ${best.average_risk.toFixed(1)}, against ${other.average_risk.toFixed(1)} on route ${other.id}.`;
    case "minutes":
      return `Weather risk is the same as on route ${other.id}, and it's ${formatDuration(other.minutes - best.minutes)} faster.`;
    case null:
      return `It matches route ${other.id} on both risk and travel time.`;
  }
}
