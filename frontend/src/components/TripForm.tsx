import { type FormEvent, useState } from "react";
import { ApiError, type FieldErrors, type Place, type PlanRequest } from "../api";
import { formatNumber } from "../lib/format";
import { PlaceInput } from "./PlaceInput";
import styles from "./TripForm.module.css";

export interface Trip {
  origin: Place;
  destination: Place;
  /** Wall-clock time at the origin, or null to leave now. */
  departure: string | null;
  loadLb: number;
  intervalMiles: number;
  session: string;
}

export const toRequest = (trip: Trip): PlanRequest => ({
  origin: trip.origin.id,
  destination: trip.destination.id,
  departure: trip.departure,
  load_lb: trip.loadLb,
  interval_miles: trip.intervalMiles,
  session: trip.session,
});

interface Props {
  initial?: Trip;
  busy: boolean;
  error: Error | null;
  onSubmit: (trip: Trip) => void;
}

const INTERVALS = [10, 25, 50];

function tomorrowMorning(): string {
  const date = new Date(Date.now() + 24 * 3600 * 1000);
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T08:00`;
}

export function TripForm({ initial, busy, error, onSubmit }: Props) {
  // One session per plan, so Google bills a search and its selection together.
  const [session, setSession] = useState(() => crypto.randomUUID());
  const [origin, setOrigin] = useState<Place | null>(initial?.origin ?? null);
  const [destination, setDestination] = useState<Place | null>(initial?.destination ?? null);
  const [leaveNow, setLeaveNow] = useState(!initial?.departure);
  const [departure, setDeparture] = useState(initial?.departure ?? tomorrowMorning);
  const [load, setLoad] = useState(formatNumber(initial?.loadLb ?? 42000));
  const [intervalMiles, setIntervalMiles] = useState(initial?.intervalMiles ?? 25);
  const [missing, setMissing] = useState<FieldErrors>({});

  const errors: FieldErrors = { ...(error instanceof ApiError ? error.fields : {}), ...missing };

  function submit(event: FormEvent) {
    event.preventDefault();
    const loadLb = Number(load.replace(/[,\s]/g, "") || NaN);
    const problems: FieldErrors = {};
    if (!origin) problems.origin = "Pick a place from the list.";
    if (!destination) problems.destination = "Pick a place from the list.";
    if (!leaveNow && !departure) problems.departure = "Enter a date and time.";
    if (!Number.isInteger(loadLb)) problems.load_lb = "Enter the load weight in pounds.";
    setMissing(problems);
    if (Object.keys(problems).length > 0 || !origin || !destination) return;

    onSubmit({
      origin,
      destination,
      departure: leaveNow ? null : departure,
      loadLb,
      intervalMiles,
      session,
    });
    setSession(crypto.randomUUID());
  }

  return (
    <form className={styles.form} onSubmit={submit} noValidate>
      <PlaceInput
        label="Origin"
        value={origin}
        session={session}
        error={errors.origin}
        onChange={setOrigin}
      />
      <PlaceInput
        label="Destination"
        value={destination}
        session={session}
        error={errors.destination}
        onChange={setDestination}
      />

      <fieldset>
        <legend className={styles.label}>Departure</legend>
        <div className={styles.segments}>
          <Segment name="when" checked={leaveNow} onChange={() => setLeaveNow(true)}>
            Leave now
          </Segment>
          <Segment name="when" checked={!leaveNow} onChange={() => setLeaveNow(false)}>
            Choose a time
          </Segment>
        </div>
        {!leaveNow && (
          <div className={styles.time}>
            <input
              className={styles.input}
              type="datetime-local"
              aria-label="Departure date and time"
              aria-describedby="departure-hint"
              aria-invalid={Boolean(errors.departure)}
              value={departure}
              onChange={(event) => setDeparture(event.target.value)}
            />
            <p id="departure-hint" className={errors.departure ? styles.error : styles.hint}>
              {errors.departure ?? "Local time at the origin, up to 10 days ahead."}
            </p>
          </div>
        )}
      </fieldset>

      <div>
        <label className={styles.label} htmlFor="load">
          Load weight
        </label>
        <div className={styles.withUnit}>
          <input
            id="load"
            className={styles.input}
            inputMode="numeric"
            autoComplete="off"
            aria-describedby="load-hint"
            aria-invalid={Boolean(errors.load_lb)}
            value={load}
            onChange={(event) => setLoad(event.target.value)}
            onBlur={() => {
              const value = Number(load.replace(/[,\s]/g, ""));
              if (load && Number.isFinite(value)) setLoad(formatNumber(value));
            }}
          />
          <span aria-hidden="true">lb</span>
        </div>
        <p id="load-hint" className={errors.load_lb ? styles.error : styles.hint}>
          {errors.load_lb ?? "Wind limits get stricter above 30,000 lb, and again above 40,000 lb."}
        </p>
      </div>

      <fieldset>
        <legend className={styles.label}>Check the weather every</legend>
        <div className={styles.segments}>
          {INTERVALS.map((miles) => (
            <Segment
              key={miles}
              name="interval"
              checked={intervalMiles === miles}
              onChange={() => setIntervalMiles(miles)}
            >
              {miles} miles
            </Segment>
          ))}
        </div>
      </fieldset>

      {error && (
        <p className={styles.failure} role="alert">
          {error.message}
        </p>
      )}
      <button className={styles.submit} type="submit" disabled={busy}>
        {busy ? "Checking routes and weather…" : "Compare routes"}
      </button>
    </form>
  );
}

interface SegmentProps {
  name: string;
  checked: boolean;
  onChange: () => void;
  children: React.ReactNode;
}

function Segment({ name, checked, onChange, children }: SegmentProps) {
  return (
    <label className={styles.segment}>
      <input
        className="visually-hidden"
        type="radio"
        name={name}
        checked={checked}
        onChange={onChange}
      />
      {children}
    </label>
  );
}
