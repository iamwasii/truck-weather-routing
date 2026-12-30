/** The backend API. Types mirror backend/trips/serializers.py. */

export type RiskLevel = "low" | "moderate" | "high" | "severe" | "no_travel";
export type Condition = "wind" | "rain" | "snow";

/** Where Moderate, High, Severe and No Travel begin, with the load rules applied. */
export type Limits = [number, number, number, number];

export interface Checkpoint {
  mile: number;
  from_mile: number;
  to_mile: number;
  lat: number;
  lng: number;
  eta: number;
  timezone: string;
  wind_mph: number;
  gust_mph: number;
  rain_in_hr: number;
  snow_in_hr: number;
  level: RiskLevel;
  causes: Condition[];
  raised_by_load: boolean;
}

export interface Route {
  id: string;
  name: string;
  polyline: string;
  miles: number;
  minutes: number;
  worst_level: RiskLevel;
  average_risk: number;
  miles_by_level: Record<RiskLevel, number>;
  checkpoints: Checkpoint[];
}

export type Criterion =
  | "no_travel_miles"
  | "severe_miles"
  | "high_miles"
  | "average_risk"
  | "minutes";

export interface Recommendation {
  route_id: string | null;
  ranking: string[];
  decided_by: Criterion | null;
}

/** Forecast on a regular grid plus the checkpoints' places. Each layer is indexed [hour from departure][point]. */
export interface Heatmap {
  step: number;
  width_miles: number;
  points: [lat: number, lng: number][];
  wind: number[][];
  rain: number[][];
  snow: number[][];
}

export interface Plan {
  departure: number;
  load_lb: number;
  limits: Record<Condition, Limits>;
  /** Miles between forecasts. More than the chosen interval on very long trips. */
  weather_every_miles: number;
  routes: Route[];
  recommendation: Recommendation;
  heatmap: Heatmap;
}

export interface Place {
  id: string;
  name: string;
  detail: string;
}

export interface PlanRequest {
  origin: string;
  destination: string;
  departure: string | null;
  load_lb: number;
  interval_miles: number;
  session: string;
}

export interface Config {
  maps_key: string;
  map_id: string | null;
  sample_routing: boolean;
}

export type FieldErrors = Partial<Record<keyof PlanRequest, string>>;

export class ApiError extends Error {
  readonly fields: FieldErrors;

  constructor(message: string, fields: FieldErrors = {}) {
    super(message);
    this.fields = fields;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api/${path}`, init);
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new ApiError("Can't reach the server. Check your connection and try again.");
  }
  if (response.ok) return response.json();
  if (response.status === 429) {
    throw new ApiError("That's a lot of requests at once. Wait a minute, then try again.");
  }
  const body: Record<string, unknown> = await response.json().catch(() => ({}));
  if (typeof body.detail === "string") throw new ApiError(body.detail);
  if (response.status === 400) {
    const fields = Object.fromEntries(
      Object.entries(body).map(([field, messages]) => [field, String([messages].flat()[0])]),
    );
    throw new ApiError("Check the highlighted fields.", fields);
  }
  throw new ApiError("Something went wrong on the server. Try again shortly.");
}

export const getConfig = () => request<Config>("config");

export const searchPlaces = (query: string, session: string, signal: AbortSignal) =>
  request<Place[]>(`places?${new URLSearchParams({ q: query, session })}`, { signal });

export const planTrip = (body: PlanRequest) =>
  request<Plan>("plan", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
