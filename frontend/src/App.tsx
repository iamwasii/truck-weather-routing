import { useMutation, useQuery } from "@tanstack/react-query";
import { lazy, Suspense, useCallback, useState } from "react";
import { getConfig, planTrip } from "./api";
import styles from "./App.module.css";
import { CheckpointTable } from "./components/CheckpointTable";
import { ForecastBar } from "./components/ForecastBar";
import { Recommendation } from "./components/Recommendation";
import { RouteList } from "./components/RouteList";
import { type Trip, TripForm, toRequest } from "./components/TripForm";
import { TripSummary } from "./components/TripSummary";
import type { HeatLayer } from "./lib/heatField";

const TripMap = lazy(() => import("./components/TripMap"));

export function App() {
  const config = useQuery({ queryKey: ["config"], queryFn: getConfig, staleTime: Infinity });
  const [editing, setEditing] = useState(true);
  const [routeId, setRouteId] = useState("");
  const [focused, setFocused] = useState<number | null>(null);
  const [hour, setHour] = useState(0);
  const [layer, setLayer] = useState<HeatLayer>("risk");

  const planning = useMutation({
    mutationFn: (trip: Trip) => planTrip(toRequest(trip)),
    onSuccess: (plan) => {
      setRouteId(plan.recommendation.route_id ?? plan.recommendation.ranking[0]!);
      setFocused(null);
      setHour(0);
      setEditing(false);
    },
  });
  const plan = planning.data;
  const route = plan?.routes.find((r) => r.id === routeId);

  const selectRoute = useCallback((id: string) => {
    setRouteId(id);
    setFocused(null);
  }, []);

  return (
    <div className={styles.app}>
      <main className={styles.panel}>
        <h1 className={styles.title}>Weather-aware truck routing</h1>
        {plan && planning.variables && !editing ? (
          <TripSummary trip={planning.variables} onEdit={() => setEditing(true)} />
        ) : (
          <TripForm
            initial={planning.variables}
            busy={planning.isPending}
            error={planning.error}
            onSubmit={planning.mutate}
          />
        )}
        {plan && route && !editing && (
          <>
            <Recommendation plan={plan} />
            <RouteList plan={plan} selectedId={routeId} hour={hour} onSelect={selectRoute} />
            <CheckpointTable
              route={route}
              intervalMiles={planning.variables.intervalMiles}
              weatherEveryMiles={plan.weather_every_miles}
              focused={focused}
              onFocus={setFocused}
            />
          </>
        )}
      </main>

      <section className={styles.map} aria-label="Route map">
        {config.data && (
          <Suspense>
            <TripMap
              config={config.data}
              plan={editing ? undefined : plan}
              routeId={routeId}
              focused={focused}
              hour={hour}
              layer={layer}
              onSelectRoute={selectRoute}
              onFocus={setFocused}
            />
          </Suspense>
        )}
        {config.isError && <p className={styles.mapError}>{config.error.message}</p>}
        {plan && route && !editing && (
          <ForecastBar
            plan={plan}
            timezone={route.checkpoints[0]!.timezone}
            hour={hour}
            layer={layer}
            onHour={setHour}
            onLayer={setLayer}
          />
        )}
      </section>
    </div>
  );
}
