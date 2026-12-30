import type { Layer } from "@deck.gl/core";
import { GoogleMapsOverlay } from "@deck.gl/google-maps";
import { BitmapLayer, IconLayer, PathLayer, ScatterplotLayer, TextLayer } from "@deck.gl/layers";
import { useMap } from "@vis.gl/react-google-maps";
import { useEffect, useMemo } from "react";
import { TRUCK_ICON } from "./truckIcon";

/** A deck.gl overlay that lives as long as the map, with its shaders compiled early. */
export function useDeckOverlay(): GoogleMapsOverlay {
  const map = useMap();
  const overlay = useMemo(() => new GoogleMapsOverlay({ interleaved: false }), []);

  useEffect(() => {
    if (!map) return;
    overlay.setMap(map);
    const stopWarmUp = warmUp(overlay);
    return () => {
      stopWarmUp();
      overlay.setMap(null);
    };
  }, [map, overlay]);

  return overlay;
}

const HIDDEN = { visible: false, getPosition: (): [number, number] => [0, 0] };

/** One hidden layer of each type the trip map draws. */
const WARM_UP_LAYERS: (() => Layer)[] = [
  () => new PathLayer({ id: "warm-path", visible: false, data: [0], getPath: () => [[0, 0], [1, 1]] }),
  () => new ScatterplotLayer({ ...HIDDEN, id: "warm-scatter", data: [0] }),
  () => new BitmapLayer({ id: "warm-bitmap", visible: false, bounds: [0, 0, 1, 1] }),
  () => new IconLayer({ ...HIDDEN, id: "warm-icon", data: [0], getIcon: () => TRUCK_ICON }),
  () => new TextLayer({ ...HIDDEN, id: "warm-text", data: [0], getText: () => "0", background: true }),
];

/**
 * The first time a browser uses a layer type it compiles that layer's shaders,
 * which can block the page for a few hundred milliseconds. Doing it one type at
 * a time while the form is being filled in keeps the first plan from freezing.
 */
function warmUp(overlay: GoogleMapsOverlay): () => void {
  let ready = 0;
  let timer = setTimeout(function next() {
    ready += 1;
    overlay.setProps({ layers: WARM_UP_LAYERS.slice(0, ready).map((create) => create()) });
    if (ready < WARM_UP_LAYERS.length) timer = setTimeout(next, 150);
  }, 300);
  return () => clearTimeout(timer);
}
