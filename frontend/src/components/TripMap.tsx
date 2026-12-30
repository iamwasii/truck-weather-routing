import { type Layer, type PickingInfo } from "@deck.gl/core";
import type { MapLibreOverlay } from "@deck.gl/maplibre";
import { BitmapLayer, IconLayer, PathLayer, ScatterplotLayer, TextLayer } from "@deck.gl/layers";
import { setWorkerUrl } from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?url";
import { useEffect, useMemo, useState } from "react";
import { AttributionControl, Map as BaseMap, Popup, useMap } from "react-map-gl/maplibre";
import type { Checkpoint, Config, Plan, Route } from "../api";
import { formatDuration, formatTime } from "../lib/format";
import { decodePolyline, type LngLat, milesBetween, RouteLine } from "../lib/geometry";
import { HeatField, type HeatLayer } from "../lib/heatField";
import { useEased } from "../lib/hooks";
import { LEVEL_COLORS, type Rgb } from "../lib/risk";
import { CheckpointPopup } from "./CheckpointPopup";
import { useDeckOverlay } from "./deckOverlay";
import { TRUCK_ICON } from "./truckIcon";
import styles from "./TripMap.module.css";

interface Props {
  config: Config;
  plan: Plan | undefined;
  routeId: string;
  focused: number | null;
  hour: number;
  layer: HeatLayer;
  onSelectRoute: (id: string) => void;
  onFocus: (checkpoint: number | null) => void;
}

// The library looks for its worker next to itself, where the build does not put it.
setWorkerUrl(workerUrl);

const INK: Rgb = [27, 42, 53];
const WHITE: Rgb = [255, 255, 255];
const FONT = "Overpass Variable, sans-serif";
const USA: [LngLat, LngLat] = [
  [-125, 24.5],
  [-66.5, 49.5],
];
const ARRIVAL_LABELS = 6;

export default function TripMap({ config, plan, ...rest }: Props) {
  return (
    <div className={styles.map}>
      <BaseMap
        mapStyle={config.map_style}
        initialViewState={{ bounds: USA }}
        dragRotate={false}
        pitchWithRotate={false}
        touchPitch={false}
        attributionControl={false}
      >
        <AttributionControl
          compact
          customAttribution={config.sample_routing ? "Open-Meteo" : "© TomTom, Open-Meteo"}
        />
        <Overlay plan={plan} {...rest} />
      </BaseMap>
      {config.sample_routing && (
        <p className={styles.notice}>Development mode: sample car routes without a TomTom key</p>
      )}
    </div>
  );
}

interface Label {
  position: LngLat;
  /** Pixels from the position, on the side facing away from the other routes. */
  offset: [x: number, y: number];
}

/** One overlay serves every plan, because creating its graphics context is slow. */
function Overlay({ plan, ...rest }: Omit<Props, "config">) {
  const overlay = useDeckOverlay();
  return plan && <TripLayers key={plan.departure} overlay={overlay} plan={plan} {...rest} />;
}

/** A route with its line decoded, ready to draw. */
interface DrawnRoute {
  route: Route;
  line: RouteLine;
  label: Label;
  stretches: { path: LngLat[]; color: Rgb }[];
}

function TripLayers({
  overlay,
  plan,
  routeId,
  focused,
  hour,
  layer,
  onSelectRoute,
  onFocus,
}: Omit<Props, "config" | "plan"> & { overlay: MapLibreOverlay; plan: Plan }) {
  const { current: map } = useMap();
  const fontReady = useFont();
  const easedHour = useEased(hour);
  const drawn = useMemo(() => drawRoutes(plan.routes), [plan]);
  const heatField = useMemo(
    () => new HeatField(plan.heatmap, drawn.map(({ line }) => line.sample(120)), plan.limits),
    [plan, drawn],
  );

  useEffect(() => {
    if (!map) return;
    const points = drawn.flatMap(({ line }) => line.points);
    let [west, south] = points[0]!;
    let [east, north] = points[0]!;
    for (const [lng, lat] of points) {
      [west, east] = [Math.min(west, lng), Math.max(east, lng)];
      [south, north] = [Math.min(south, lat), Math.max(north, lat)];
    }
    // Room for the arrival labels, which phones do not show.
    const side = map.getContainer().clientWidth > 600 ? 100 : 40;
    const padding = { top: 40, right: side, bottom: 210, left: side };
    map.fitBounds([west, south, east, north], { padding, duration: 0 });
  }, [map, drawn]);

  const heat = useMemo(() => {
    const { width, height, bounds } = heatField;
    return new BitmapLayer({
      id: "heat",
      image: new ImageData(heatField.render(layer, easedHour), width, height),
      bounds,
    });
  }, [heatField, layer, easedHour]);

  const selected = drawn.find(({ route }) => route.id === routeId) ?? drawn[0]!;
  const roads = useMemo(
    () => roadLayers(drawn, selected, fontReady, onSelectRoute, onFocus),
    [drawn, selected, fontReady, onSelectRoute, onFocus],
  );
  const truck = useMemo(
    () =>
      new IconLayer<DrawnRoute>({
        id: "truck",
        data: [selected],
        getPosition: ({ route, line }) => line.at(shareDriven(route, plan.departure, easedHour)),
        getIcon: () => TRUCK_ICON,
        getSize: 34,
        updateTriggers: { getPosition: easedHour },
      }),
    [selected, plan.departure, easedHour],
  );

  useEffect(() => overlay.setProps({ layers: [heat, ...roads, truck] }), [
    overlay,
    heat,
    roads,
    truck,
  ]);
  useEffect(() => () => overlay.setProps({ layers: [] }), [overlay]);

  const checkpoint = focused === null ? undefined : selected.route.checkpoints[focused];
  if (!checkpoint) return null;
  return (
    <Popup
      longitude={checkpoint.lng}
      latitude={checkpoint.lat}
      offset={12}
      closeButton={false}
      closeOnClick={false}
      focusAfterOpen={false}
      className={styles.popup}
    >
      <CheckpointPopup checkpoint={checkpoint} loadLb={plan.load_lb} />
    </Popup>
  );
}

/** Text layers draw their letters once, so they have to wait for the font. */
function useFont(): boolean {
  const [ready, setReady] = useState(false);
  useEffect(() => {
    const done = () => setReady(true);
    document.fonts.load(`600 14px "Overpass Variable"`).then(done, done);
  }, []);
  return ready;
}

function drawRoutes(routes: Route[]): DrawnRoute[] {
  const lines = routes.map((route) => new RouteLine(decodePolyline(route.polyline)));
  return routes.map((route, i) => ({
    route,
    line: lines[i]!,
    label: placeLabel(
      lines[i]!,
      lines.filter((_, other) => other !== i),
    ),
    stretches: riskStretches(route, lines[i]!),
  }));
}

/** The line cut wherever the risk level changes. */
function riskStretches(route: Route, line: RouteLine) {
  const runs: { level: Checkpoint["level"]; from: number; to: number }[] = [];
  for (const { level, from_mile: from, to_mile: to } of route.checkpoints) {
    const last = runs.at(-1);
    if (last?.level === level) last.to = to;
    else runs.push({ level, from, to });
  }
  return runs.map(({ level, from, to }) => ({
    path: line.slice(from / route.miles, to / route.miles),
    color: LEVEL_COLORS[level],
  }));
}

/** Puts a label where the route is farthest from the others, on its outer side. */
function placeLabel(line: RouteLine, others: RouteLine[]): Label {
  const otherPoints = others.flatMap((other) => other.sample(80));
  let best = { distance: -1, position: line.at(0.5), nearest: line.at(0.5) };
  for (const position of line.sample(40).slice(6, -6)) {
    let distance = Infinity;
    let nearest = position;
    for (const other of otherPoints) {
      const miles = milesBetween(position, other);
      if (miles < distance) [distance, nearest] = [miles, other];
    }
    if (distance > best.distance && distance < Infinity) best = { distance, position, nearest };
  }
  const east = best.position[0] - best.nearest[0];
  const north = best.position[1] - best.nearest[1];
  const length = Math.hypot(east, north);
  if (length === 0) return { position: best.position, offset: [0, -26] };
  return { position: best.position, offset: [(east / length) * 72, (-north / length) * 28] };
}

/** Share of a route's miles behind the truck, from the checkpoint ETAs. */
function shareDriven(route: Route, departure: number, hour: number): number {
  const now = departure + hour * 3600;
  const next = route.checkpoints.findIndex((checkpoint) => checkpoint.eta >= now);
  if (next === -1) return 1;
  if (next === 0) return 0;
  const [from, to] = [route.checkpoints[next - 1]!, route.checkpoints[next]!];
  const t = (now - from.eta) / (to.eta - from.eta);
  return (from.mile + (to.mile - from.mile) * t) / route.miles;
}

function roadLayers(
  drawn: DrawnRoute[],
  selected: DrawnRoute,
  fontReady: boolean,
  onSelectRoute: (id: string) => void,
  onFocus: (checkpoint: number | null) => void,
): Layer[] {
  const others = drawn.filter((item) => item !== selected);
  const selectOnClick = ({ object }: PickingInfo<DrawnRoute>) => {
    if (object) onSelectRoute(object.route.id);
    return true;
  };
  // A phone has no room for arrival times; they are in the table and popups.
  const showArrivals = fontReady && !matchMedia("(max-width: 860px)").matches;
  // Arrival times sit under the checkpoints, so they never hide a risk level.
  return [
    ...lineLayers("other", others, { color: WHITE, width: 8 }, selectOnClick),
    ...lineLayers("selected", [selected], { color: INK, width: 9 }, selectOnClick),
    new ScatterplotLayer<Checkpoint>({
      ...CHECKPOINT_STYLE,
      id: "other-checkpoints",
      data: others.flatMap((item) => item.route.checkpoints),
      ...checkpointSize(selected.route, 3.5, 1),
    }),
    ...(showArrivals ? [arrivalLabels(selected.route)] : []),
    new ScatterplotLayer<Checkpoint>({
      ...CHECKPOINT_STYLE,
      id: "checkpoints",
      data: selected.route.checkpoints,
      ...checkpointSize(selected.route, 6.5, 2),
      pickable: true,
      autoHighlight: true,
      highlightColor: [...INK, 255],
      onHover: ({ index }) => onFocus(index === -1 ? null : index),
    }),
    ...(fontReady ? [routeLabels([...others, selected], selected, selectOnClick)] : []),
  ];
}

const CHECKPOINT_STYLE = {
  getPosition: ({ lng, lat }: Checkpoint): LngLat => [lng, lat],
  getFillColor: ({ level }: Checkpoint) => LEVEL_COLORS[level],
  getLineColor: WHITE,
  stroked: true,
} as const;

const METERS_PER_MILE = 1609.344;

/**
 * Sized on the ground, up to a limit in pixels. Zoomed out on a long trip, dots
 * of a fixed size would merge into a band that hides the risk colours.
 */
function checkpointSize({ checkpoints }: Route, maxRadius: number, maxOutline: number) {
  const spacing = (checkpoints[1]!.mile - checkpoints[0]!.mile) * METERS_PER_MILE;
  return {
    radiusUnits: "meters",
    getRadius: spacing * 0.3,
    radiusMinPixels: 2,
    radiusMaxPixels: maxRadius,
    lineWidthUnits: "meters",
    getLineWidth: spacing * 0.09,
    lineWidthMaxPixels: maxOutline,
  } as const;
}

/** Lines coloured by risk, on a wider casing that also takes the clicks. */
function lineLayers(
  id: string,
  routes: DrawnRoute[],
  casing: { color: Rgb; width: number },
  onClick: (info: PickingInfo<DrawnRoute>) => boolean,
): Layer[] {
  return [
    new PathLayer<DrawnRoute>({
      id: `${id}-casing`,
      data: routes,
      getPath: ({ line }) => line.points,
      getColor: casing.color,
      getWidth: casing.width,
      widthUnits: "pixels",
      capRounded: true,
      jointRounded: true,
      pickable: true,
      onClick,
    }),
    new PathLayer<DrawnRoute["stretches"][number]>({
      id: `${id}-risk`,
      data: routes.flatMap(({ stretches }) => stretches),
      getPath: ({ path }) => path,
      getColor: ({ color }) => color,
      getWidth: casing.width - 4,
      widthUnits: "pixels",
      jointRounded: true,
    }),
  ];
}

function arrivalLabels({ checkpoints }: Route): Layer {
  const last = checkpoints.length - 1;
  const every = Math.max(1, Math.ceil(last / ARRIVAL_LABELS));
  const labelled = checkpoints
    .map((checkpoint, i) => ({
      checkpoint,
      offset: besideRoute(checkpoints[Math.max(0, i - 1)]!, checkpoints[Math.min(last, i + 1)]!),
    }))
    .filter((_, i) => i === last || (i % every === 0 && last - i >= every / 2));
  return new TextLayer<(typeof labelled)[number]>({
    id: "arrivals",
    data: labelled,
    getPosition: ({ checkpoint: { lng, lat } }) => [lng, lat],
    getText: ({ checkpoint: { eta, timezone } }) => formatTime(eta, timezone, false),
    getPixelOffset: ({ offset }) => offset,
    getSize: 13,
    getColor: INK,
    fontFamily: FONT,
    fontWeight: 600,
    background: true,
    getBackgroundColor: [255, 255, 255, 225],
    backgroundPadding: [5, 3, 5, 1],
    backgroundBorderRadius: 3,
  });
}

/** Pixel offset for a label that clears the road between two points, on its lower side. */
function besideRoute(from: Checkpoint, to: Checkpoint): [x: number, y: number] {
  const east = (to.lng - from.lng) * Math.cos((from.lat * Math.PI) / 180);
  const north = to.lat - from.lat;
  const length = Math.hypot(east, north) || 1;
  const side = east < 0 ? -1 : 1;
  return [((side * north) / length) * 52, ((side * east) / length) * 21];
}

function routeLabels(
  routes: DrawnRoute[],
  selected: DrawnRoute,
  onClick: (info: PickingInfo<DrawnRoute>) => boolean,
): Layer {
  return new TextLayer<DrawnRoute>({
    id: "route-labels",
    data: routes,
    getPosition: ({ label }) => label.position,
    getPixelOffset: ({ label }) => label.offset,
    getText: ({ route: { id, minutes } }) => `${id}   ${formatDuration(minutes)}`,
    getSize: 15,
    getColor: (item) => (item === selected ? WHITE : INK),
    fontFamily: FONT,
    fontWeight: 700,
    background: true,
    getBackgroundColor: (item) => (item === selected ? INK : WHITE),
    getBorderColor: INK,
    getBorderWidth: 1.5,
    backgroundPadding: [9, 6, 9, 3],
    backgroundBorderRadius: 5,
    pickable: true,
    onClick,
  });
}
