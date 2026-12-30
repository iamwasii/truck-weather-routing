import { describe, expect, it } from "vitest";
import type { Limits, Plan, RiskLevel, Route } from "../api";
import { explain } from "./explain";
import { formatDuration, formatReading, formatTime } from "./format";
import { decodePolyline, RouteLine } from "./geometry";
import { bandRange, riskPosition } from "./risk";

describe("riskPosition", () => {
  const wind: Limits = [25, 35, 45, 55];

  it("changes band exactly at each limit", () => {
    expect(riskPosition(0, wind, "wind")).toBe(0);
    expect(riskPosition(12.5, wind, "wind")).toBe(0.5);
    expect(riskPosition(25, wind, "wind")).toBe(1);
    expect(riskPosition(40, wind, "wind")).toBe(2.5);
    expect(riskPosition(55, wind, "wind")).toBe(4);
    expect(riskPosition(200, wind, "wind")).toBe(5);
  });

  it("treats exactly 1.00 in/hr of rain as Severe, but 55 mph as No Travel", () => {
    const rain: Limits = [0.1, 0.25, 0.5, 1];
    expect(Math.floor(riskPosition(1, rain, "rain"))).toBe(3);
    expect(Math.floor(riskPosition(1.001, rain, "rain"))).toBe(4);
    expect(Math.floor(riskPosition(55, wind, "wind"))).toBe(4);
  });

  it("skips a band the load rules have closed", () => {
    const heavyLoad: Limits = [25, 35, 35, 45];
    expect(riskPosition(34, heavyLoad, "wind")).toBeCloseTo(1.9);
    expect(riskPosition(35, heavyLoad, "wind")).toBe(3);
    expect(riskPosition(45, heavyLoad, "wind")).toBe(4);
    expect(bandRange("high", heavyLoad)).toBeNull();
    expect(bandRange("severe", heavyLoad)).toBe("35–45");
  });
});

describe("route geometry", () => {
  it("decodes the format's documented example", () => {
    expect(decodePolyline("_p~iF~ps|U_ulLnnqC_mqNvxq`@")).toEqual([
      [-120.2, 38.5],
      [-120.95, 40.7],
      [-126.453, 43.252],
    ]);
  });

  it("finds positions and slices by share of length", () => {
    const line = new RouteLine([
      [-100, 40],
      [-99, 40],
      [-96, 40],
    ]);
    expect(line.at(0)).toEqual([-100, 40]);
    expect(line.at(1)).toEqual([-96, 40]);
    expect(line.at(0.5)[0]).toBeCloseTo(-98);
    const slice = line.slice(0.125, 0.5);
    expect(slice.map(([lng]) => Math.round(lng * 10) / 10)).toEqual([-99.5, -99, -98]);
  });
});

describe("formatting", () => {
  it("never rounds a reading up to the next risk limit", () => {
    expect(formatReading(34.9, 0)).toBe("34");
    expect(formatReading(0.249, 2)).toBe("0.24");
    expect(formatReading(0.29, 2)).toBe("0.29");
    expect(formatReading(35, 0)).toBe("35");
  });

  it("formats durations", () => {
    expect([formatDuration(45), formatDuration(120), formatDuration(1066)]).toEqual([
      "45 min",
      "2 h",
      "17 h 46 min",
    ]);
  });

  it("shows times in the place's own zone", () => {
    const time = Date.UTC(2026, 11, 30, 21, 20) / 1000;
    expect(formatTime(time, "America/Denver")).toBe("Wed 2:20 PM MST");
    expect(formatTime(time, "America/Chicago")).toBe("Wed 3:20 PM CST");
  });
});

describe("explain", () => {
  function route(id: string, minutes: number, miles: Partial<Record<RiskLevel, number>> = {}): Route {
    return {
      id,
      name: "",
      polyline: "",
      miles: 1000,
      minutes,
      worst_level: "low",
      average_risk: 0,
      miles_by_level: { low: 0, moderate: 0, high: 0, severe: 0, no_travel: 0, ...miles },
      checkpoints: [],
    };
  }
  const plan = (routes: Route[], recommendation: Plan["recommendation"]) =>
    ({ routes, recommendation }) as Plan;

  it("names the deciding number and the time it costs", () => {
    const routes = [route("1", 600, { severe: 40 }), route("2", 690, { severe: 10 })];
    expect(
      explain(plan(routes, { route_id: "2", ranking: ["2", "1"], decided_by: "severe_miles" })),
    ).toEqual({
      headline: "Take route 2",
      reason:
        "It has fewer Severe miles than route 1: 10 against 40. It takes 1 h 30 min longer than route 1.",
    });
  });

  it("says why a faster route was passed over", () => {
    const routes = [
      route("1", 600, { no_travel: 75 }),
      route("2", 700, { severe: 100 }),
      route("3", 868, { severe: 75 }),
    ];
    const { reason } = explain(
      plan(routes, { route_id: "3", ranking: ["3", "2", "1"], decided_by: "severe_miles" }),
    );
    expect(reason).toBe(
      "It has fewer Severe miles than route 2: 75 against 100. Route 1 is 4 h 28 min faster but runs into No Travel weather for 75 mi.",
    );
  });

  it("advises against leaving when every route is No Travel", () => {
    const routes = [route("1", 600, { no_travel: 40 }), route("2", 690, { no_travel: 90 })];
    const { headline, reason } = explain(
      plan(routes, { route_id: null, ranking: ["1", "2"], decided_by: "no_travel_miles" }),
    );
    expect(headline).toBe("Don't leave at this time");
    expect(reason).toContain("Route 1 has the least, 40 mi");
  });
});
