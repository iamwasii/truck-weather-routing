import { formatNumber } from "../lib/format";
import type { Trip } from "./TripForm";
import styles from "./TripSummary.module.css";

interface Props {
  trip: Trip;
  onEdit: () => void;
}

export function TripSummary({ trip, onEdit }: Props) {
  return (
    <div className={styles.summary}>
      <div>
        <p className={styles.places}>
          {trip.origin.name} to {trip.destination.name}
        </p>
        <p className={styles.details}>
          {formatNumber(trip.loadLb)} lb load, {trip.intervalMiles}-mile checks
        </p>
      </div>
      <button type="button" className={styles.edit} onClick={onEdit}>
        Change trip
      </button>
    </div>
  );
}
