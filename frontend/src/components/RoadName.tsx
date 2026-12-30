import styles from "./RoadName.module.css";

/** Shows the roads in a route's name as highway shields, or the name if it has none. */
export function RoadName({ name }: { name: string }) {
  const roads = [...new Set(name.match(/\b(?:I|US)-\d+\b/g))].slice(0, 3);
  if (roads.length === 0) return <span className={styles.plain}>{name || "Local roads"}</span>;
  return (
    <span className={styles.roads}>
      {roads.map((road) => (
        <Shield key={road} road={road} />
      ))}
    </span>
  );
}

const INTERSTATE =
  "M14 1.500C11.5 3.3 8 3.8 4.8 2.7 1.3 6.5.6 11 2.3 15.5 4.1 20.5 8.4 24.3 14 26.500c5.6-2.2 9.9-6 11.7-11C27.4 11 26.7 6.5 23.2 2.7 20 3.8 16.5 3.3 14 1.500Z";
const US_ROUTE =
  "M4.5 1.5 14 3l9.5-1.500L27 6c-1.5 3-1 5.5 0 8.5 1 5-4 9-13 12-9-3-14-7-13-12 1-3 1.5-5.5 0-8.500Z";

function Shield({ road }: { road: string }) {
  const [system, number] = road.split("-") as [string, string];
  const interstate = system === "I";
  return (
    <svg className={styles.shield} viewBox="0 0 28 28" role="img" aria-label={road}>
      <path
        d={interstate ? INTERSTATE : US_ROUTE}
        fill={interstate ? "var(--blue)" : "#fff"}
        stroke={interstate ? "none" : "var(--ink)"}
        strokeWidth="1.5"
      />
      <text
        x="14"
        y="18.5"
        textAnchor="middle"
        fontSize={number.length > 2 ? 10 : 12.5}
        fontWeight="700"
        fill={interstate ? "#fff" : "var(--ink)"}
      >
        {number}
      </text>
    </svg>
  );
}
