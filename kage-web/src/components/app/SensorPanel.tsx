"use client";

import { useCallback, useEffect, useState } from "react";
import { kageFetch } from "@/lib/config";
import type { SensorData } from "@/lib/types/kage";
import ConsolePanel from "./ConsolePanel";

export default function SensorPanel() {
  const [data, setData] = useState<SensorData | null>(null);
  const [loaded, setLoaded] = useState(false);

  const fetchSensors = useCallback(async () => {
    try {
      const res = await kageFetch("sensors/latest");
      if (res.ok) setData(await res.json());
    } catch {
      /* offline */
    } finally {
      setLoaded(true);
    }
  }, []);

  const isLive = Boolean(data?.connected && !data?.mock);

  useEffect(() => {
    fetchSensors();
    const interval = setInterval(fetchSensors, isLive ? 10000 : 3500);
    return () => clearInterval(interval);
  }, [fetchSensors, isLive]);

  const statusBadge = (
    <span
      className={`tagline flex items-center gap-1.5 rounded-full border px-2.5 py-1 ${
        isLive
          ? "border-emerald-200 bg-emerald-50 text-emerald-800 dark:border-emerald-800/50 dark:bg-emerald-950/40 dark:text-emerald-300"
          : "border-default surface-muted text-muted"
      }`}
    >
      <span
        className={`h-1.5 w-1.5 rounded-full ${
          isLive ? "bg-emerald-500" : "animate-pulse bg-slate-400"
        }`}
      />
      {isLive ? "Live" : loaded ? "Offline" : "Searching…"}
    </span>
  );

  if (!isLive) {
    return (
      <ConsolePanel title="ELSA Sensors" tag="Environmental tier" action={statusBadge}>
        {!loaded ? (
          <div className="flex items-center gap-2 py-2">
            <span className="h-2 w-2 animate-bounce rounded-full bg-[var(--kage-accent)] [animation-delay:-0.2s]" />
            <span className="h-2 w-2 animate-bounce rounded-full bg-[var(--kage-accent)] [animation-delay:-0.1s]" />
            <span className="h-2 w-2 animate-bounce rounded-full bg-[var(--kage-accent)]" />
            <span className="body-2 ml-1 text-muted">Reading sensors…</span>
          </div>
        ) : (
          <p className="body-2 text-muted">
            No live sensor readings. Connect to the ELSA Wi‑Fi and retry from the
            Sensors tab — mock data is not shown.
          </p>
        )}
      </ConsolePanel>
    );
  }

  const metrics = [
    { label: "Temperature", value: data.temperature, unit: "°C" },
    { label: "Humidity", value: data.humidity, unit: "%" },
    { label: "PM2.5", value: data.pm25, unit: "µg/m³" },
    { label: "PM10", value: data.pm10, unit: "µg/m³" },
    { label: "CO₂", value: data.co2, unit: "ppm" },
    { label: "TVOC", value: data.tvoc, unit: "ppb" },
  ];

  return (
    <ConsolePanel
      title="ELSA Sensors"
      tag="Environmental tier"
      action={statusBadge}
    >
      <div className="grid grid-cols-2 gap-2">
        {metrics.map((m) => (
          <div
            key={m.label}
            className="rounded-xl border-default surface-muted px-3 py-2.5"
          >
            <p className="tagline text-[10px] text-muted">{m.label}</p>
            <p className="mt-1 font-semibold text-primary">
              {m.value ?? "—"}
              {m.value != null && (
                <span className="ml-0.5 text-xs font-normal text-muted">
                  {m.unit}
                </span>
              )}
            </p>
          </div>
        ))}
      </div>
      {(data.airQuality || data.air_quality) && (
        <p className="body-2 mt-4 text-muted">
          Air quality{" "}
          <span className="font-semibold text-primary">
            {data.airQuality ?? data.air_quality}
          </span>
        </p>
      )}
    </ConsolePanel>
  );
}
