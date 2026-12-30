import { describe, expect, it } from "vitest";
import type { Condition, Heatmap, Limits } from "../api";
import { HeatField } from "./heatField";
import { LEVEL_COLORS } from "./risk";

const LIMITS: Record<Condition, Limits> = {
  wind: [25, 35, 45, 55],
  rain: [0.1, 0.25, 0.5, 1],
  snow: [0.5, 1, 2, 3],
};

/** A 9 x 5 grid along a straight west-east route. */
function heatmap(wind: (hour: number, lng: number) => number, rain = 0): Heatmap {
  const points: [number, number][] = [];
  for (let lat = 39; lat <= 41; lat += 0.5) {
    for (let lng = -102; lng <= -98; lng += 0.5) points.push([lat, lng]);
  }
  const hours = Array.from({ length: 49 }, (_, hour) => hour);
  return {
    step: 0.5,
    width_miles: 40,
    points,
    wind: hours.map((hour) => points.map(([, lng]) => wind(hour, lng))),
    rain: hours.map(() => points.map(() => rain)),
    snow: hours.map(() => points.map(() => 0)),
  };
}

const ROUTE = [Array.from({ length: 41 }, (_, i): [number, number] => [-102 + i / 10, 40])];

function pixel(field: HeatField, rgba: Uint8ClampedArray, x: number, y: number) {
  const index = (Math.floor(y * field.height) * field.width + Math.floor(x * field.width)) * 4;
  return Array.from(rgba.slice(index, index + 4));
}

describe("HeatField", () => {
  it("uses the colour of the risk level", () => {
    const field = new HeatField(heatmap(() => 40), ROUTE, LIMITS);
    const [r, g, b, alpha] = pixel(field, field.render("wind", 0), 0.5, 0.5);
    expect([r, g, b]).toEqual(LEVEL_COLORS.high);
    expect(alpha).toBeGreaterThan(150);
  });

  it("is transparent away from the corridor", () => {
    const field = new HeatField(heatmap(() => 40), ROUTE, LIMITS);
    const rgba = field.render("wind", 0);
    expect(pixel(field, rgba, 0.5, 0.01)[3]).toBe(0);
    expect(pixel(field, rgba, 0.5, 0.99)[3]).toBe(0);
  });

  it("shows where the weather is", () => {
    const field = new HeatField(heatmap((_, lng) => (lng > -100 ? 50 : 5)), ROUTE, LIMITS);
    const rgba = field.render("wind", 0);
    expect(pixel(field, rgba, 0.85, 0.5).slice(0, 3)).toEqual(LEVEL_COLORS.severe);
    expect(pixel(field, rgba, 0.15, 0.5).slice(0, 3)).toEqual(LEVEL_COLORS.low);
  });

  it("follows the hour, blends between hours, and holds at the ends", () => {
    const field = new HeatField(heatmap((hour) => (hour < 24 ? 5 : 75)), ROUTE, LIMITS);
    const at = (hour: number) => pixel(field, field.render("wind", hour), 0.5, 0.5);
    expect(at(23).slice(0, 3)).toEqual(LEVEL_COLORS.low);
    expect(at(24).slice(0, 3)).toEqual(LEVEL_COLORS.no_travel);
    expect(at(23.5)).not.toEqual(at(23));
    expect(at(-1)).toEqual(at(0));
    expect(at(60)).toEqual(at(48));
  });

  it("never shows a level that the load rules have closed", () => {
    // Above 40,000 lb, wind goes straight from Moderate to Severe at 35 mph.
    const heavyLoad = { ...LIMITS, wind: [25, 35, 35, 45] as Limits };
    const field = new HeatField(heatmap((_, lng) => (lng + 102) * 15), ROUTE, heavyLoad);
    const rgba = field.render("wind", 0);
    const row = Array.from({ length: 50 }, (_, i) => pixel(field, rgba, i / 50, 0.5).slice(0, 3));
    expect(row).toContainEqual(LEVEL_COLORS.moderate);
    expect(row).toContainEqual(LEVEL_COLORS.severe);
    expect(row).not.toContainEqual(LEVEL_COLORS.high);
  });

  it("shows a checkpoint's own forecast even between calm grid points", () => {
    const map = heatmap(() => 5);
    map.points.push([40, -99.75]);
    for (const frame of map.wind) frame.push(50);
    for (const frame of [...map.rain, ...map.snow]) frame.push(0);
    const field = new HeatField(map, ROUTE, LIMITS);
    const [west, , east] = field.bounds;
    const x = (-99.75 - west) / (east - west);
    const color = pixel(field, field.render("wind", 0), x, 0.5).slice(0, 3);
    expect(color).not.toEqual(LEVEL_COLORS.low);
  });

  it("takes the worst condition for overall risk", () => {
    const field = new HeatField(heatmap(() => 5, 0.7), ROUTE, LIMITS);
    const color = (layer: "risk" | "wind") =>
      pixel(field, field.render(layer, 0), 0.5, 0.5).slice(0, 3);
    expect(color("risk")).toEqual(LEVEL_COLORS.severe);
    expect(color("wind")).toEqual(LEVEL_COLORS.low);
  });
});
