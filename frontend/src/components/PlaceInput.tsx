import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { type KeyboardEvent, useId, useState } from "react";
import { type Place, searchPlaces } from "../api";
import { useDebounced } from "../lib/hooks";
import styles from "./PlaceInput.module.css";
import formStyles from "./TripForm.module.css";

interface Props {
  label: string;
  value: Place | null;
  error?: string;
  onChange: (place: Place | null) => void;
}

const MIN_QUERY = 3; // Shorter ones match everything, and searches are limited

const placeLabel = (place: Place) => [place.name, place.detail].filter(Boolean).join(", ");

/** Text field with place suggestions, following the ARIA combobox pattern. */
export function PlaceInput({ label, value, error, onChange }: Props) {
  const id = useId();
  const [text, setText] = useState(value ? placeLabel(value) : "");
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);

  const query = useDebounced(text.trim(), 250);
  const search = useQuery({
    queryKey: ["places", query],
    queryFn: ({ signal }) => searchPlaces(query, signal),
    enabled: open && !value && query.length >= MIN_QUERY,
    placeholderData: keepPreviousData,
    staleTime: 5 * 60 * 1000,
  });
  const places = search.data ?? [];
  const showList = open && !value && text.trim().length >= MIN_QUERY && (search.isSuccess || search.isError);

  function choose(place: Place) {
    setText(placeLabel(place));
    setOpen(false);
    onChange(place);
  }

  function onKeyDown(event: KeyboardEvent) {
    if (!showList) return;
    const choice = places[active];
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const step = event.key === "ArrowDown" ? 1 : -1;
      setActive((active + step + places.length) % (places.length || 1));
    } else if (event.key === "Enter" && choice) {
      event.preventDefault();
      choose(choice);
    } else if (event.key === "Escape") {
      setOpen(false);
    }
  }

  return (
    <div className={styles.field}>
      <label className={formStyles.label} htmlFor={id}>
        {label}
      </label>
      <input
        id={id}
        className={formStyles.input}
        role="combobox"
        aria-expanded={showList}
        aria-controls={`${id}-list`}
        aria-autocomplete="list"
        aria-activedescendant={showList && places[active] ? `${id}-${active}` : undefined}
        aria-invalid={Boolean(error && !value)}
        aria-describedby={error ? `${id}-error` : undefined}
        autoComplete="off"
        placeholder="City or address"
        value={text}
        onChange={(event) => {
          setText(event.target.value);
          setOpen(true);
          setActive(0);
          if (value) onChange(null);
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        onKeyDown={onKeyDown}
      />
      {showList && (
        <ul id={`${id}-list`} className={styles.list} role="listbox" aria-label={label}>
          {places.map((place, index) => (
            <li
              key={place.id}
              id={`${id}-${index}`}
              className={styles.option}
              role="option"
              aria-selected={index === active}
              // Choosing on mousedown happens before the input loses focus.
              onMouseDown={(event) => {
                event.preventDefault();
                choose(place);
              }}
              onMouseEnter={() => setActive(index)}
            >
              {place.name} <span>{place.detail}</span>
            </li>
          ))}
          {places.length === 0 && (
            <li className={styles.empty}>
              {search.isError ? search.error.message : "No matching places."}
            </li>
          )}
        </ul>
      )}
      {error && !value && (
        <p id={`${id}-error`} className={formStyles.error}>
          {error}
        </p>
      )}
    </div>
  );
}
