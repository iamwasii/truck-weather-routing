import { type CSSProperties, useEffect, useRef, useState } from "react";
import type { Plan } from "../api";
import { formatTime } from "../lib/format";
import type { HeatLayer } from "../lib/heatField";
import { bandRange, LEVEL_LABELS, LEVELS, UNITS } from "../lib/risk";
import styles from "./ForecastBar.module.css";

interface Props {
  plan: Plan;
  timezone: string;
  hour: number;
  layer: HeatLayer;
  onHour: (hour: number) => void;
  onLayer: (layer: HeatLayer) => void;
}

const MAX_HOUR = 48;
const HOURS_PER_SECOND = 3;
const TICKS = [0, 12, 24, 36, 48];
const LAYERS: [HeatLayer, string][] = [
  ["risk", "Overall risk"],
  ["wind", "Wind"],
  ["rain", "Rain"],
  ["snow", "Snow"],
];

export function ForecastBar({ plan, timezone, hour, layer, onHour, onLayer }: Props) {
  const [playing, setPlaying] = useState(false);
  usePlayback(playing, hour, onHour, () => setPlaying(false));

  const shownHour = Math.round(hour);
  const time = formatTime(plan.departure + shownHour * 3600, timezone);
  const offset = shownHour === 0 ? "at departure" : `${shownHour} h after departure`;

  function togglePlay() {
    if (playing) onHour(shownHour);
    else if (hour >= MAX_HOUR) onHour(0);
    setPlaying(!playing);
  }

  return (
    <section className={styles.bar} aria-label="Weather forecast">
      <div className={styles.top}>
        <p className={styles.time}>
          <strong>{time}</strong> <span>{offset}</span>
        </p>
        <fieldset className={styles.layers}>
          <legend className="visually-hidden">Weather shown on the map</legend>
          {LAYERS.map(([value, label]) => (
            <label key={value} className={styles.layer}>
              <input
                className="visually-hidden"
                type="radio"
                name="layer"
                checked={layer === value}
                onChange={() => onLayer(value)}
              />
              {label}
            </label>
          ))}
        </fieldset>
      </div>

      <div className={styles.controls}>
        <button
          type="button"
          className={styles.play}
          onClick={togglePlay}
          aria-label={playing ? "Pause forecast" : "Play forecast"}
        >
          <svg viewBox="0 0 16 16" aria-hidden="true">
            <path d={playing ? "M3 2h3.500v12H3zM9.5 2H13v12H9.500z" : "M4 2l9.5 6L4 14z"} />
          </svg>
        </button>
        <div className={styles.slider}>
          <input
            type="range"
            min={0}
            max={MAX_HOUR}
            step={1}
            value={shownHour}
            aria-label="Hours after departure"
            aria-valuetext={`${time}, ${offset}`}
            style={{ "--progress": `${(hour / MAX_HOUR) * 100}%` } as CSSProperties}
            onChange={(event) => {
              setPlaying(false);
              onHour(event.target.valueAsNumber);
            }}
          />
          <div className={styles.ticks} aria-hidden="true">
            {TICKS.map((tick) => (
              <span key={tick}>{tick === 0 ? "0 h" : `+${tick} h`}</span>
            ))}
          </div>
        </div>
      </div>

      <Legend plan={plan} layer={layer} />
    </section>
  );
}

function Legend({ plan, layer }: { plan: Plan; layer: HeatLayer }) {
  return (
    <div className={styles.legend}>
      <ul>
        {LEVELS.map((level) => {
          const range = layer === "risk" ? "" : bandRange(level, plan.limits[layer]);
          return (
            range !== null && (
              <li key={level}>
                <span className={styles.swatch} style={{ background: `var(--risk-${level})` }} />
                {LEVEL_LABELS[level]} {range && <span className={styles.range}>{range}</span>}
              </li>
            )
          );
        })}
        {layer !== "risk" && <li className={styles.range}>{UNITS[layer]}</li>}
      </ul>
      <p>
        Shading is the weather at the slider's time. Route colors are the weather when you get there.
      </p>
    </div>
  );
}

/** Advances the hour while playing, and calls `onEnd` at the last one. */
function usePlayback(
  playing: boolean,
  hour: number,
  onHour: (hour: number) => void,
  onEnd: () => void,
) {
  const latest = useRef({ hour, onHour, onEnd });
  useEffect(() => {
    latest.current = { hour, onHour, onEnd };
  });
  useEffect(() => {
    if (!playing) return;
    let previous = performance.now();
    let frame = requestAnimationFrame(function step(now) {
      const next = latest.current.hour + ((now - previous) / 1000) * HOURS_PER_SECOND;
      previous = now;
      latest.current.onHour(Math.min(MAX_HOUR, next));
      if (next >= MAX_HOUR) latest.current.onEnd();
      else frame = requestAnimationFrame(step);
    });
    return () => cancelAnimationFrame(frame);
  }, [playing]);
}
