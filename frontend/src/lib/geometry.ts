/** Route geometry. Points are [lng, lat], the order deck.gl uses. */

export type LngLat = [lng: number, lat: number];

export function decodePolyline(encoded: string): LngLat[] {
  const points: LngLat[] = [];
  let index = 0;
  let lat = 0;
  let lng = 0;
  const next = () => {
    let result = 0;
    let shift = 0;
    let chunk: number;
    do {
      chunk = encoded.charCodeAt(index++) - 63;
      result |= (chunk & 0x1f) << shift;
      shift += 5;
    } while (chunk >= 0x20);
    return result & 1 ? ~(result >> 1) : result >> 1;
  };
  while (index < encoded.length) {
    lat += next();
    lng += next();
    points.push([lng / 1e5, lat / 1e5]);
  }
  return points;
}

export const MILES_PER_DEGREE = 69.09;

/** Flat-earth distance, accurate enough between neighbouring points. */
export function milesBetween(a: LngLat, b: LngLat): number {
  const cosLat = Math.cos((((a[1] + b[1]) / 2) * Math.PI) / 180);
  return Math.hypot((b[0] - a[0]) * cosLat, b[1] - a[1]) * MILES_PER_DEGREE;
}

/** A route's line, addressed by share of its length from 0 to 1. */
export class RouteLine {
  readonly points: LngLat[];
  private readonly shares: number[];

  constructor(points: LngLat[]) {
    this.points = points;
    const lengths = [0];
    for (let i = 1; i < points.length; i++) {
      lengths.push(lengths[i - 1]! + milesBetween(points[i - 1]!, points[i]!));
    }
    const total = lengths.at(-1) || 1;
    this.shares = lengths.map((length) => length / total);
  }

  at(share: number): LngLat {
    const right = this.shares.findIndex((s) => s >= share);
    if (right === 0) return this.points[0]!;
    if (right === -1) return this.points.at(-1)!;
    const [from, to] = [this.shares[right - 1]!, this.shares[right]!];
    const t = to === from ? 0 : (share - from) / (to - from);
    const [a, b] = [this.points[right - 1]!, this.points[right]!];
    return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
  }

  slice(from: number, to: number): LngLat[] {
    const inside = this.points.filter((_, i) => this.shares[i]! > from && this.shares[i]! < to);
    return [this.at(from), ...inside, this.at(to)];
  }

  /** Evenly spaced points including both ends. */
  sample(count: number): LngLat[] {
    return Array.from({ length: count + 1 }, (_, i) => this.at(i / count));
  }
}
