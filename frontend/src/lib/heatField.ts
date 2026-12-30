/**
 * Draws the forecast grid as a smooth image that follows the route corridor.
 *
 * A stock heatmap layer colours by how many points are nearby, which says
 * nothing about wind speed. Here each pixel is a weighted average of the
 * forecast around it. The weights don't depend on the hour, so they are worked
 * out once per trip, and a frame is just a few multiplications per pixel:
 * dragging the slider costs a few milliseconds and never waits for the network.
 */

import type { Condition, Heatmap, Limits } from "../api";
import { LEVEL_COLORS, LEVELS, riskPosition } from "./risk";
import { type LngLat, MILES_PER_DEGREE } from "./geometry";

export type HeatLayer = "risk" | Condition;

const MAX_PIXELS_PER_SIDE = 300; // The GPU smooths it up to screen size
const REACH = 1.9; // Grid steps within which a forecast point influences a pixel
const CORE = 0.15; // Grid steps; higher is smoother, lower follows each point more closely
const FADE_FROM = 0.55; // Share of the corridor's width where it starts to fade out

const mercatorY = (lat: number) => Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360));
const inverseMercatorY = (y: number) => (Math.atan(Math.exp(y)) * 360) / Math.PI - 90;

export class HeatField {
  readonly bounds: [west: number, south: number, east: number, north: number];
  readonly width: number;
  readonly height: number;

  /** For visible pixel i: its position, opacity, and weights[starts[i]..starts[i+1]]. */
  private readonly pixels: Uint32Array;
  private readonly opacities: Float32Array;
  private readonly starts: Uint32Array;
  private readonly nodes: Uint16Array;
  private readonly weights: Float32Array;

  private readonly heatmap: Heatmap;
  private readonly limits: Record<Condition, Limits>;

  constructor(heatmap: Heatmap, routes: LngLat[][], limits: Record<Condition, Limits>) {
    this.heatmap = heatmap;
    this.limits = limits;

    const { points, step, width_miles: corridor } = heatmap;
    const lats = points.map(([lat]) => lat);
    const lngs = points.map(([, lng]) => lng);
    const west = Math.min(...lngs) - step;
    const east = Math.max(...lngs) + step;
    const south = Math.min(...lats) - step;
    const north = Math.max(...lats) + step;
    this.bounds = [west, south, east, north];

    // Rows are evenly spaced on the Web Mercator map, not in latitude.
    const top = mercatorY(north);
    const bottom = mercatorY(south);
    const aspect = ((east - west) * Math.PI) / 180 / (top - bottom);
    this.width = Math.round(MAX_PIXELS_PER_SIDE * Math.min(1, aspect));
    this.height = Math.round(MAX_PIXELS_PER_SIDE / Math.max(1, aspect));

    const pixels: number[] = [];
    const opacities: number[] = [];
    const starts = [0];
    const nodes: number[] = [];
    const weights: number[] = [];
    const routePoints = routes.flat();
    for (let row = 0; row < this.height; row++) {
      const lat = inverseMercatorY(top - ((row + 0.5) / this.height) * (top - bottom));
      // This runs for every pixel, so each row first drops whatever is out of its reach.
      const nearbyNodes = lats.flatMap((nodeLat, node) =>
        Math.abs(nodeLat - lat) <= REACH * step ? [node] : [],
      );
      const nearbyRoute = routePoints.filter(
        ([, pointLat]) => Math.abs(pointLat - lat) * MILES_PER_DEGREE < corridor,
      );
      for (let column = 0; column < this.width; column++) {
        const lng = west + ((column + 0.5) / this.width) * (east - west);
        const opacity = edgeFade(distanceToRoutes(lng, lat, nearbyRoute) / corridor);
        if (opacity === 0) continue;

        const first = weights.length;
        let total = 0;
        for (const node of nearbyNodes) {
          const dLat = (lats[node]! - lat) / step;
          const dLng = (lngs[node]! - lng) / step;
          const squared = dLat * dLat + dLng * dLng;
          if (squared > REACH * REACH) continue;
          // Falls to zero at REACH, and is steep near a point so that the map
          // shows a checkpoint's own forecast where the checkpoint is.
          const weight = (1 - Math.sqrt(squared) / REACH) ** 2 / (squared + CORE * CORE);
          nodes.push(node);
          weights.push(weight);
          total += weight;
        }
        if (total === 0) continue;
        for (let i = first; i < weights.length; i++) weights[i]! /= total;
        pixels.push(row * this.width + column);
        opacities.push(opacity);
        starts.push(weights.length);
      }
    }
    this.pixels = Uint32Array.from(pixels);
    this.opacities = Float32Array.from(opacities);
    this.starts = Uint32Array.from(starts);
    this.nodes = Uint16Array.from(nodes);
    this.weights = Float32Array.from(weights);
  }

  /**
   * RGBA pixels for an hour from departure. Fractions blend the hours either side.
   *
   * The weather is averaged first and rated second. Averaging ratings instead
   * would invent levels: halfway between Moderate and Severe is not High.
   */
  render(layer: HeatLayer, hour: number): Uint8ClampedArray<ArrayBuffer> {
    // Overall risk is the worst of the three conditions, as it is for checkpoints.
    const conditions: Condition[] = layer === "risk" ? ["wind", "rain", "snow"] : [layer];
    const positions = new Float32Array(this.pixels.length);
    for (const condition of conditions) this.raisePositions(positions, condition, hour);

    const rgba = new Uint8ClampedArray(this.width * this.height * 4);
    for (let i = 0; i < positions.length; i++) {
      const position = positions[i]!;
      const band = Math.min(LEVELS.length - 1, Math.floor(position));
      const color = BAND_COLORS[band]!;
      const pixel = this.pixels[i]! * 4;
      rgba[pixel] = color[0];
      rgba[pixel + 1] = color[1];
      rgba[pixel + 2] = color[2];
      rgba[pixel + 3] = 255 * bandOpacity(band, position) * this.opacities[i]!;
    }
    return rgba;
  }

  /** Raises each pixel's risk position to that of one condition, where that is worse. */
  private raisePositions(positions: Float32Array, condition: Condition, hour: number): void {
    const values = this.valuesAt(condition, hour);
    if (values.every((value) => value === 0)) return; // Often true of rain and snow
    const limits = this.limits[condition];
    const { starts, nodes, weights } = this;
    let k = 0;
    for (let i = 0; i < positions.length; i++) {
      const end = starts[i + 1]!;
      let value = 0;
      for (; k < end; k++) value += values[nodes[k]!]! * weights[k]!;
      const position = riskPosition(value, limits, condition);
      if (position > positions[i]!) positions[i] = position;
    }
  }

  private valuesAt(condition: Condition, hour: number): Float32Array {
    const frames = this.heatmap[condition];
    const last = frames.length - 1;
    const before = Math.min(last, Math.max(0, Math.floor(hour)));
    const from = frames[before]!;
    const to = frames[Math.min(last, before + 1)]!;
    const blend = Math.min(1, Math.max(0, hour - before));
    return Float32Array.from(from, (value, node) => value + (to[node]! - value) * blend);
  }
}

const BAND_COLORS = LEVELS.map((level) => LEVEL_COLORS[level]);

/** Calm weather is a faint wash that deepens towards the first limit; hazards stand out. */
const bandOpacity = (band: number, position: number) =>
  band === 0 ? 0.14 + 0.22 * position : 0.62 + 0.04 * band;

function distanceToRoutes(lng: number, lat: number, routePoints: LngLat[]): number {
  const cosLat = Math.cos((lat * Math.PI) / 180);
  let nearest = Infinity;
  for (const point of routePoints) {
    const east = (point[0] - lng) * cosLat;
    const north = point[1] - lat;
    nearest = Math.min(nearest, east * east + north * north);
  }
  return Math.sqrt(nearest) * MILES_PER_DEGREE;
}

function edgeFade(share: number): number {
  const t = Math.min(1, Math.max(0, (1 - share) / (1 - FADE_FROM)));
  return t * t * (3 - 2 * t);
}
