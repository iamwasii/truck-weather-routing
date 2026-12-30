export function formatDuration(minutes: number): string {
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  if (hours === 0) return `${rest} min`;
  return rest === 0 ? `${hours} h` : `${hours} h ${rest} min`;
}

/** Such as "Wed 2:20 PM MST", in the time zone of the place. */
export function formatTime(unixSeconds: number, timeZone: string, withZone = true): string {
  return new Intl.DateTimeFormat("en-US", {
    weekday: "short",
    hour: "numeric",
    minute: "2-digit",
    timeZone,
    timeZoneName: withZone ? "short" : undefined,
  })
    .format(unixSeconds * 1000)
    .replace(",", "");
}

/** Rounds down, so a reading just under a risk limit never displays as the limit. */
export function formatReading(value: number, digits: number): string {
  const scale = 10 ** digits;
  return (Math.floor(value * scale + 1e-6) / scale).toFixed(digits);
}

export const formatNumber = (value: number) => value.toLocaleString("en-US");
export const formatMiles = (miles: number) => `${formatNumber(Math.round(miles))} mi`;
