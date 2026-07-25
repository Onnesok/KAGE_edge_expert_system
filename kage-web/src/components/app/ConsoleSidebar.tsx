"use client";

import { useCallback, useEffect, useState } from "react";
import { createPortal } from "react-dom";
import AuditLog from "@/components/app/AuditLog";
import AgentControls from "@/components/app/AgentControls";
import SessionsPanel from "@/components/app/SessionsPanel";
import SystemPanel from "@/components/app/SystemPanel";
import ToolParamDialog from "@/components/app/ToolParamDialog";
import BrainwaveIcon from "@/components/BrainwaveIcon";
import {
  anomalyToolActions,
  cameraActions,
  categoryMeta,
  sidebarTabs,
  toolIcons,
} from "@/lib/tool-icons";
import { disc02, file02, recording03, searchMd } from "@/lib/brainwave/assets";
import { getKageVideoFeedUrl, kageFetch } from "@/lib/config";
import type { ToolCatalog, WebToolDefinition } from "@/lib/tool-definitions";
import type { ChatMessage, SensorData } from "@/lib/types/kage";

type SidebarTab = (typeof sidebarTabs)[number]["id"];

interface ConsoleSidebarProps {
  open: boolean;
  onToggle: () => void;
  onTool: (toolId: string, params?: Record<string, string>) => void;
  onCameraAction: (
    action: "start_stream" | "stop_stream" | "take_photo" | "analyze_frame",
    prompt?: string,
  ) => void;
  messages: ChatMessage[];
  processing?: boolean;
  wsConnected: boolean;
  elsaConnected: boolean;
  onDeleteMessage?: (id: string) => void;
  onClearAudit?: () => void;
  sessionId?: string;
  onSwitchSession?: (id: string) => void;
  onNewSession?: () => void | Promise<string>;
  onDeleteSession?: (id: string) => void | Promise<void>;
  onClearShortTerm?: () => void | Promise<void>;
  mobile?: boolean;
}

const TABS = sidebarTabs;

function TabIcon({ src, active }: { src: string; active?: boolean }) {
  return (
    <BrainwaveIcon
      src={src}
      size={20}
      variant={active ? "tab-active" : "tab-inactive"}
    />
  );
}

function PanelCard({
  accentClass,
  icon,
  title,
  subtitle,
  children,
}: {
  accentClass: string;
  icon: string;
  title: string;
  subtitle?: string;
  children: React.ReactNode;
}) {
  return (
    <div className="overflow-visible rounded-2xl border border-default surface-raised shadow-sm dark:shadow-none">
      <div className={`flex items-center gap-3 border-b border-default px-4 py-3 ${accentClass}`}>
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-default surface-muted">
          <BrainwaveIcon src={icon} size={22} variant="on-dark" />
        </div>
        <div className="min-w-0">
          <h3 className="font-code text-xs font-bold uppercase tracking-wider text-primary">
            {title}
          </h3>
          {subtitle && (
            <p className="truncate text-xs text-muted">{subtitle}</p>
          )}
        </div>
      </div>
      <div className="p-4">{children}</div>
    </div>
  );
}

interface WifiStatus {
  supported?: boolean;
  current_ssid?: string | null;
  elsa_ssid?: string | null;
  on_elsa?: boolean;
  regular_ssid?: string | null;
}

function SensorSummary() {
  const [data, setData] = useState<SensorData | null>(null);
  const [wifi, setWifi] = useState<WifiStatus | null>(null);
  const [busy, setBusy] = useState<"elsa" | "main" | "retry" | "snapshot" | null>(
    null,
  );
  const [note, setNote] = useState<string | null>(null);
  // Last on-demand snapshot (survives switching back to the internet Wi‑Fi).
  const [snapshot, setSnapshot] = useState<{ data: SensorData; at: number } | null>(
    null,
  );
  const [now, setNow] = useState(() => Date.now());
  // Only the very first probe shows a spinner — background polls stay quiet so
  // the panel doesn't flash on every 4s tick.
  const [firstLoad, setFirstLoad] = useState(true);

  const loadSensors = useCallback(async () => {
    try {
      const res = await kageFetch("sensors/latest");
      if (res.ok) setData(await res.json());
    } catch {
      /* offline */
    } finally {
      setFirstLoad(false);
    }
  }, []);

  const loadWifi = useCallback(async () => {
    try {
      const res = await kageFetch("sensors/wifi");
      if (res.ok) setWifi(await res.json());
    } catch {
      /* offline */
    }
  }, []);

  const isLive = Boolean(data?.connected && !data?.mock);

  // Poll fast until hardware is live, then back off to a calm interval. Refresh
  // Wi‑Fi status on every tick too, so the SSID never goes stale after a switch.
  useEffect(() => {
    loadSensors();
    loadWifi();
    const interval = isLive ? 10000 : 4000;
    const t = setInterval(() => {
      loadSensors();
      loadWifi();
    }, interval);
    return () => clearInterval(t);
  }, [loadSensors, loadWifi, isLive]);

  const runAction = useCallback(
    async (kind: "elsa" | "main" | "retry") => {
      const endpoint =
        kind === "elsa"
          ? "sensors/wifi/elsa"
          : kind === "main"
            ? "sensors/wifi/main"
            : "sensors/retry";
      setBusy(kind);
      setNote(kind === "retry" ? "Re-probing ELSA…" : "Switching Wi‑Fi…");
      try {
        const res = await kageFetch(endpoint, { method: "POST" });
        const json = await res.json().catch(() => ({}));
        setNote(json.message || (json.ok ? "Done." : "Failed."));
        if (json.sensors) setData(json.sensors);
      } catch {
        setNote("Request failed — is kage-api running?");
      } finally {
        setBusy(null);
        await Promise.all([loadSensors(), loadWifi()]);
        // Burst-poll so live readings surface right after connecting.
        if (kind !== "main") {
          for (let i = 0; i < 4; i++) {
            await new Promise((r) => setTimeout(r, 1500));
            await loadSensors();
          }
        }
      }
    },
    [loadSensors, loadWifi],
  );

  const runSnapshot = useCallback(async () => {
    setBusy("snapshot");
    setNote("Hopping to ELSA for a reading…");
    try {
      const res = await kageFetch("sensors/snapshot", { method: "POST" });
      const json = await res.json().catch(() => ({}));
      setNote(json.message || (json.ok ? "Snapshot captured." : "Failed."));
      if (json.ok && json.sensors) {
        setSnapshot({ data: json.sensors as SensorData, at: Date.now() });
      }
    } catch {
      setNote("Request failed — is kage-api running?");
    } finally {
      setBusy(null);
      await loadWifi();
    }
  }, [loadWifi]);

  // Live tick so the snapshot "x s ago" label stays fresh.
  useEffect(() => {
    if (!snapshot) return;
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, [snapshot]);

  // Live continuous readings win; otherwise fall back to the last snapshot.
  const showData: SensorData | null = isLive ? data : snapshot?.data ?? null;
  const isSnapshot = !isLive && Boolean(snapshot);
  const snapshotAge = snapshot ? Math.max(0, Math.round((now - snapshot.at) / 1000)) : 0;

  const items = [
    { label: "Temperature", value: showData?.temperature, unit: "°C" },
    { label: "Humidity", value: showData?.humidity, unit: "%" },
    { label: "PM2.5", value: showData?.pm25, unit: "µg/m³" },
    { label: "CO₂", value: showData?.co2, unit: "ppm" },
  ];

  const onElsa = Boolean(wifi?.on_elsa);
  const wifiSupported = wifi?.supported !== false;

  return (
    <div className="space-y-3">
      <div
        className={`flex items-center justify-between rounded-lg border px-3 py-2 text-xs ${
          isLive
            ? "border-emerald-200 bg-emerald-50 text-emerald-800 dark:border-emerald-800/50 dark:bg-emerald-950/30 dark:text-emerald-300"
            : busy || firstLoad
              ? "border-default surface-muted text-secondary"
              : isSnapshot
                ? "border-sky-200 bg-sky-50 text-sky-800 dark:border-sky-800/50 dark:bg-sky-950/30 dark:text-sky-300"
                : "border-default surface-muted text-muted"
        }`}
      >
        <span className="flex items-center gap-2">
          <span
            className={`h-2 w-2 rounded-full ${
              isLive
                ? "bg-emerald-500"
                : busy || firstLoad
                  ? "animate-pulse bg-[var(--kage-accent)]"
                  : isSnapshot
                    ? "bg-sky-500"
                    : "bg-slate-400"
            }`}
          />
          {isLive
            ? data?.stale
              ? "ELSA live · reconnecting…"
              : "ELSA live"
            : busy === "elsa"
              ? "Connecting to ELSA…"
              : busy === "main"
                ? "Switching to main…"
                : busy === "retry"
                  ? "Searching for ELSA…"
                  : busy === "snapshot"
                    ? "Reading sensor…"
                    : firstLoad
                      ? "Checking ELSA…"
                      : isSnapshot
                        ? "Snapshot (internet kept)"
                        : "ELSA offline"}
        </span>
        <span className="font-semibold">
          {isLive
            ? "Connected"
            : busy || firstLoad
              ? "Working"
              : isSnapshot
                ? "Sampled"
                : "No hardware"}
        </span>
      </div>

      {/* Wi‑Fi controls */}
      <div className="rounded-xl border border-default surface-muted p-3">
        <div className="mb-2 flex items-center justify-between">
          <p className="text-[10px] font-bold uppercase tracking-wider text-muted">
            Wi‑Fi
          </p>
          <span className="truncate text-[11px] text-secondary">
            {wifi?.current_ssid
              ? `On: ${wifi.current_ssid}`
              : "Network unknown"}
          </span>
        </div>
        {wifiSupported ? (
          <div className="grid grid-cols-2 gap-2">
            <button
              type="button"
              disabled={busy !== null || onElsa}
              onClick={() => void runAction("elsa")}
              className="kage-btn-solid rounded-lg px-2 py-2 text-xs font-semibold disabled:opacity-50"
              title={`Connect to ${wifi?.elsa_ssid ?? "ELSA AP"}`}
            >
              {busy === "elsa"
                ? "Connecting…"
                : onElsa
                  ? "On ELSA Wi‑Fi"
                  : "Connect ELSA Wi‑Fi"}
            </button>
            <button
              type="button"
              disabled={busy !== null}
              onClick={() => void runAction("main")}
              className="kage-chip rounded-lg px-2 py-2 text-xs font-semibold disabled:opacity-50"
              title="Switch back to your internet Wi‑Fi"
            >
              {busy === "main" ? "Switching…" : "Main Wi‑Fi"}
            </button>
          </div>
        ) : (
          <p className="text-[11px] text-muted">
            Auto Wi‑Fi switching is Windows-only. Connect to{" "}
            <span className="font-semibold">
              {wifi?.elsa_ssid ?? "the ELSA AP"}
            </span>{" "}
            manually.
          </p>
        )}
        {!onElsa && (
          <button
            type="button"
            disabled={busy !== null}
            onClick={() => void runSnapshot()}
            className="kage-btn-solid mt-2 w-full rounded-lg px-2 py-2 text-xs font-semibold disabled:opacity-50"
            title="Briefly join ELSA, take one reading, then switch back to your internet Wi‑Fi"
          >
            {busy === "snapshot"
              ? "Reading sensor…"
              : "Snapshot (keep internet)"}
          </button>
        )}
        <button
          type="button"
          disabled={busy !== null}
          onClick={() => void runAction("retry")}
          className="mt-2 w-full rounded-lg border border-default px-2 py-1.5 text-[11px] font-semibold text-secondary transition hover:text-primary disabled:opacity-50"
        >
          {busy === "retry" ? "Retrying…" : "Retry sensor connection"}
        </button>
        {note && (
          <p className="mt-2 text-[11px] leading-snug text-muted">{note}</p>
        )}
      </div>

      {showData ? (
        <>
          {isSnapshot && (
            <div className="flex items-center justify-between rounded-lg border border-sky-200 bg-sky-50 px-3 py-1.5 text-[11px] dark:border-sky-800/50 dark:bg-sky-950/30">
              <span className="font-semibold text-sky-800 dark:text-sky-300">
                Snapshot · {snapshotAge}s ago
              </span>
              <button
                type="button"
                disabled={busy !== null}
                onClick={() => void runSnapshot()}
                className="font-semibold text-sky-700 hover:underline disabled:opacity-50 dark:text-sky-300"
              >
                {busy === "snapshot" ? "Reading…" : "Refresh"}
              </button>
            </div>
          )}
          <div className="grid grid-cols-2 gap-2">
            {items.map((item) => (
              <div key={item.label} className="rounded-xl surface-muted px-3 py-3">
                <p className="text-[10px] font-medium uppercase tracking-wide text-muted">
                  {item.label}
                </p>
                <p className="mt-1 text-lg font-semibold text-primary">
                  {item.value ?? "—"}
                  {item.value != null && (
                    <span className="ml-0.5 text-xs font-normal text-muted">
                      {item.unit}
                    </span>
                  )}
                </p>
              </div>
            ))}
          </div>
          {(showData?.airQuality || showData?.air_quality) && (
            <div className="flex items-center justify-between rounded-xl bg-emerald-50 px-3 py-2.5 text-sm dark:bg-emerald-950/30">
              <span className="text-emerald-800 dark:text-emerald-300">
                Air quality
              </span>
              <span className="font-semibold text-emerald-900 dark:text-emerald-200">
                {showData?.airQuality ?? showData?.air_quality}
              </span>
            </div>
          )}
        </>
      ) : busy || firstLoad ? (
        <div className="flex items-center gap-3 rounded-xl border border-default surface-muted px-4 py-3.5">
          <span className="h-4 w-4 shrink-0 animate-spin rounded-full border-2 border-[var(--kage-accent)] border-t-transparent" />
          <p className="text-sm text-secondary">
            {busy === "elsa"
              ? "Joining ELSA Wi‑Fi and reading sensors…"
              : busy === "retry"
                ? "Re‑probing ELSA hardware…"
                : busy === "main"
                  ? "Switching back to your main Wi‑Fi…"
                  : "Checking for ELSA hardware…"}
          </p>
        </div>
      ) : onElsa ? (
        <div className="rounded-xl border border-dashed border-default px-4 py-5 text-center">
          <p className="text-sm text-secondary">No reading yet</p>
          <p className="mt-1 text-xs text-muted">
            This PC is on{" "}
            <span className="font-semibold">{wifi?.elsa_ssid ?? "the ELSA AP"}</span>{" "}
            but the sensor hasn&apos;t answered. Tap{" "}
            <span className="font-semibold">Retry</span> and check the ESP32 is
            powered on.
          </p>
        </div>
      ) : (
        <div className="rounded-xl border border-dashed border-default surface-muted px-4 py-4 text-center">
          <p className="text-sm font-semibold text-primary">
            Not on the ELSA network
          </p>
          <p className="mt-1 text-xs text-muted">
            The backend reads the sensor over Wi‑Fi, so this PC must join{" "}
            <span className="font-semibold">{wifi?.elsa_ssid ?? "Grax_server"}</span>.
            {wifi?.current_ssid ? (
              <>
                {" "}
                It&apos;s currently on{" "}
                <span className="font-semibold">{wifi.current_ssid}</span>.
              </>
            ) : null}{" "}
            Tap <span className="font-semibold">Connect ELSA Wi‑Fi</span> above
            (you&apos;ll lose internet until you switch back).
          </p>
        </div>
      )}
    </div>
  );
}

function ActionTile({
  icon,
  label,
  hint,
  accent,
  onClick,
}: {
  icon: string;
  label: string;
  hint?: string;
  accent: string;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="kage-tile flex min-h-[5.5rem] flex-col items-center justify-center gap-2 rounded-xl p-3 text-center transition hover:shadow-md dark:hover:shadow-none"
    >
      <div
        className={`flex h-11 w-11 items-center justify-center rounded-xl border ${accent}`}
      >
        <BrainwaveIcon src={icon} size={22} variant="on-dark" />
      </div>
      <span className="text-sm font-semibold leading-snug text-primary">{label}</span>
      {hint && <span className="text-xs text-secondary">{hint}</span>}
    </button>
  );
}

export default function ConsoleSidebar({
  open,
  onToggle,
  onTool,
  onCameraAction,
  messages,
  processing = false,
  wsConnected,
  elsaConnected,
  onDeleteMessage,
  onClearAudit,
  sessionId,
  onSwitchSession,
  onNewSession,
  onDeleteSession,
  onClearShortTerm,
  mobile = false,
}: ConsoleSidebarProps) {
  const [tab, setTab] = useState<SidebarTab>("tools");
  const [catalog, setCatalog] = useState<ToolCatalog | null>(null);
  const [toolFilter, setToolFilter] = useState<"essentials" | "all" | "mcp" | "skill" | "builtin">(
    "essentials",
  );
  const [toolQuery, setToolQuery] = useState("");
  const [paramTool, setParamTool] = useState<WebToolDefinition | null>(null);
  const [videoUrl, setVideoUrl] = useState(getKageVideoFeedUrl);
  const cameraMeta = categoryMeta.Camera;

  useEffect(() => {
    setVideoUrl(getKageVideoFeedUrl());
  }, []);

  useEffect(() => {
    const load = () => {
      kageFetch("tools")
        .then((r) => (r.ok ? r.json() : null))
        .then((data) => data && setCatalog(data))
        .catch(() => {});
    };
    load();
    const t = setInterval(load, 12000);
    return () => clearInterval(t);
  }, []);

  const handleToolClick = useCallback(
    (tool: WebToolDefinition) => {
      if (tool.params.length > 0) {
        setParamTool(tool);
      } else {
        onTool(tool.id);
      }
    },
    [onTool],
  );

  const auditCount = messages.filter(
    (m) =>
      m.role === "tool" ||
      m.role === "user" ||
      (m.role === "assistant" && (m.route || (m.toolsUsed && m.toolsUsed.length > 0))),
  ).length;

  const toolCount = catalog?.tools.length ?? 0;
  const counts = catalog?.counts ?? {
    total: toolCount,
    builtin: 0,
    mcp: 0,
    skill: 0,
  };

  const visibleTools = (() => {
    if (!catalog) return [] as WebToolDefinition[];
    let list: WebToolDefinition[] = [];
    if (toolFilter === "essentials") {
      list = catalog.featured_tools?.length
        ? catalog.featured_tools
        : catalog.tools.slice(0, 12);
    } else if (toolFilter === "all") {
      list = catalog.tools;
    } else if (toolFilter === "mcp") {
      list = catalog.by_source?.mcp ?? catalog.tools.filter((t) => t.source === "mcp");
    } else if (toolFilter === "skill") {
      list = catalog.by_source?.skill ?? catalog.tools.filter((t) => t.source === "skill");
    } else {
      list = catalog.by_source?.builtin ?? catalog.tools.filter((t) => t.source === "builtin");
    }
    const q = toolQuery.trim().toLowerCase();
    if (!q) return list;
    return list.filter(
      (t) =>
        t.label.toLowerCase().includes(q) ||
        t.id.toLowerCase().includes(q) ||
        (t.description || "").toLowerCase().includes(q) ||
        t.category.toLowerCase().includes(q),
    );
  })();

  const toolsByCategory = (() => {
    const grouped: Record<string, WebToolDefinition[]> = {};
    for (const tool of visibleTools) {
      const cat = tool.category.startsWith("mcp:")
        ? `MCP · ${tool.category.slice(4)}`
        : tool.category;
      if (!grouped[cat]) grouped[cat] = [];
      grouped[cat].push(tool);
    }
    return grouped;
  })();

  useEffect(() => {
    if (!mobile || !open) return;
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = prev;
    };
  }, [mobile, open]);

  const content = (
    <div className="flex h-full min-h-0 flex-col surface-sidebar">
      <div className="flex shrink-0 items-center justify-between border-default surface px-4 py-3.5">
        {open ? (
          <div>
            <p className="tagline text-[10px] text-muted">KAGE console</p>
            <h2 className="text-sm font-semibold text-primary">Control panel</h2>
          </div>
        ) : (
          <span className="mx-auto text-xs font-bold text-muted">K</span>
        )}
        <button
          type="button"
          onClick={onToggle}
          aria-label={open ? "Collapse panel" : "Expand panel"}
          className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-default surface-raised text-muted transition hover:text-primary"
        >
          {open ? "‹" : "›"}
        </button>
      </div>

      {open && (
        <div className="shrink-0 border-b border-default surface px-1.5 py-2 sm:px-2 sm:py-2.5">
          <div className="grid grid-cols-4 gap-1 sm:grid-cols-7">
            {TABS.map((t) => {
              const badge =
                t.id === "audit"
                  ? auditCount
                  : t.id === "tools"
                    ? visibleTools.length || toolCount
                    : 0;
              return (
              <button
                key={t.id}
                type="button"
                onClick={() => setTab(t.id)}
                className={`relative flex min-h-[3.25rem] flex-col items-center justify-center gap-0.5 rounded-xl px-0.5 py-2 text-[9px] font-semibold transition sm:min-h-0 sm:gap-1 sm:px-1 sm:py-2.5 sm:text-[10px] ${
                  tab === t.id
                    ? "kage-tab-active"
                    : "text-muted hover:bg-black/5 hover:text-primary dark:hover:bg-white/10"
                }`}
              >
                <TabIcon src={t.icon} active={tab === t.id} />
                {t.label}
                {badge > 0 && (
                  <span className="absolute -right-0.5 -top-0.5 min-w-[1.1rem] rounded-full bg-[var(--kage-accent)] px-1 text-[9px] font-bold text-white">
                    {badge > 99 ? "99+" : badge}
                  </span>
                )}
              </button>
            );
            })}
          </div>
        </div>
      )}

      <div className="chat-scroll min-h-0 flex-1 overflow-y-auto p-3 sm:p-4">
        {open ? (
          <div className="space-y-4">
            {tab === "sensors" && (
              <PanelCard
                accentClass="bg-emerald-50/80 dark:bg-emerald-950/25"
                icon={recording03}
                title="ELSA sensors"
                subtitle="Live environmental telemetry"
              >
                <SensorSummary />
              </PanelCard>
            )}

            {tab === "camera" && (
              <PanelCard
                accentClass={cameraMeta.headerAccent}
                icon={cameraMeta.icon}
                title="Camera / VLM"
                subtitle={cameraMeta.description}
              >
                <div className="mb-4 overflow-hidden rounded-xl border border-default surface-muted">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={videoUrl}
                    alt="Camera feed"
                    className="aspect-video w-full object-cover opacity-90"
                    onError={(e) => {
                      (e.target as HTMLImageElement).style.display = "none";
                    }}
                  />
                </div>
                <div className="grid grid-cols-2 gap-2">
                  {cameraActions.map((cam) => (
                    <ActionTile
                      key={cam.id}
                      icon={toolIcons[cam.id] ?? cameraMeta.icon}
                      label={cam.label}
                      hint={cam.hint}
                      accent={cameraMeta.color}
                      onClick={() =>
                        onCameraAction(
                          cam.action,
                          "prompt" in cam ? cam.prompt : undefined,
                        )
                      }
                    />
                  ))}
                </div>
                <p className="mb-2 mt-4 font-code text-[10px] font-bold uppercase tracking-wider text-muted">
                  Anomaly detection (thesis)
                </p>
                <div className="grid grid-cols-2 gap-2">
                  {anomalyToolActions.map((a) => (
                    <ActionTile
                      key={a.id}
                      icon={toolIcons[a.id] ?? cameraMeta.icon}
                      label={a.label}
                      hint={a.hint}
                      accent={cameraMeta.color}
                      onClick={() => onTool(a.id)}
                    />
                  ))}
                </div>
              </PanelCard>
            )}

            {tab === "tools" &&
              (catalog ? (
                <>
                  <div className="space-y-2 rounded-xl border border-default surface-raised px-3 py-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <p className="text-sm text-secondary">
                        <span className="font-semibold text-primary">{visibleTools.length}</span>{" "}
                        shown · {counts.total ?? toolCount} total
                        {(counts.mcp ?? 0) > 0 && (
                          <span className="text-muted"> · {counts.mcp} MCP</span>
                        )}
                        {(counts.skill ?? 0) > 0 && (
                          <span className="text-muted"> · {counts.skill} skill</span>
                        )}
                      </p>
                      <button
                        type="button"
                        onClick={() =>
                          kageFetch("tools")
                            .then((r) => (r.ok ? r.json() : null))
                            .then((data) => data && setCatalog(data))
                            .catch(() => {})
                        }
                        className="font-code text-[10px] font-bold uppercase tracking-wider kage-accent hover:underline"
                      >
                        Refresh
                      </button>
                    </div>
                    <input
                      type="search"
                      value={toolQuery}
                      onChange={(e) => setToolQuery(e.target.value)}
                      placeholder="Search tools…"
                      className="kage-field w-full rounded-lg px-3 py-2 text-sm outline-none focus:ring-2 focus:ring-[var(--kage-accent)]/30"
                    />
                    <div className="flex flex-wrap gap-1">
                      {(
                        [
                          { id: "essentials" as const, label: "Essentials" },
                          { id: "builtin" as const, label: `Built-in (${counts.builtin ?? 0})` },
                          { id: "mcp" as const, label: `MCP (${counts.mcp ?? 0})` },
                          { id: "skill" as const, label: `Skills (${counts.skill ?? 0})` },
                          { id: "all" as const, label: "All" },
                        ]
                      ).map((f) => (
                        <button
                          key={f.id}
                          type="button"
                          onClick={() => setToolFilter(f.id)}
                          className={`rounded-md px-2 py-1 text-[10px] font-bold uppercase tracking-wide ${
                            toolFilter === f.id ? "kage-chip-active" : "kage-chip"
                          }`}
                        >
                          {f.label}
                        </button>
                      ))}
                    </div>
                    {toolFilter === "mcp" && (counts.mcp ?? 0) === 0 && (
                      <p className="text-[11px] text-muted">
                        No MCP tools yet — install Playwright / others under Models → MCP.
                      </p>
                    )}
                    {toolFilter === "skill" && (counts.skill ?? 0) === 0 && (
                      <p className="text-[11px] text-muted">
                        No skill tools yet — install from Models → Skills store.
                      </p>
                    )}
                  </div>
                  {Object.keys(toolsByCategory).length === 0 ? (
                    <p className="rounded-xl border border-dashed border-default px-3 py-6 text-center text-sm text-muted">
                      No tools match this filter.
                    </p>
                  ) : (
                    Object.entries(toolsByCategory).map(([catName, tools]) => {
                      const metaKey = catName.startsWith("MCP")
                        ? "Web"
                        : catName in categoryMeta
                          ? catName
                          : "Other";
                      const meta = categoryMeta[metaKey] ?? categoryMeta.Other;
                      return (
                        <PanelCard
                          key={catName}
                          accentClass={meta.headerAccent}
                          icon={meta.icon}
                          title={`${catName} (${tools.length})`}
                          subtitle={
                            catName.startsWith("MCP")
                              ? "From connected MCP server — tap to run"
                              : meta.description
                          }
                        >
                          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                            {tools.map((tool) => (
                              <ActionTile
                                key={tool.id}
                                icon={toolIcons[tool.id] ?? meta.icon}
                                label={tool.label}
                                hint={
                                  tool.source && tool.source !== "builtin"
                                    ? `${tool.source}${tool.description ? ` · ${tool.description.slice(0, 40)}` : ""}`
                                    : tool.description
                                      ? tool.description.length > 48
                                        ? `${tool.description.slice(0, 48)}…`
                                        : tool.description
                                      : tool.params.length > 0
                                        ? `${tool.params.length} field(s)`
                                        : undefined
                                }
                                accent={meta.color}
                                onClick={() => handleToolClick(tool)}
                              />
                            ))}
                          </div>
                        </PanelCard>
                      );
                    })
                  )}
                </>
              ) : (
                <p className="text-sm text-muted">Loading tools from KAGE API…</p>
              ))}

            {tab === "settings" && (
              <PanelCard
                accentClass="bg-violet-50/80 dark:bg-violet-950/25"
                icon={searchMd}
                title="Models & agents"
                subtitle="Hybrid LLM routing, skills, MCP, permissions"
              >
                <AgentControls />
              </PanelCard>
            )}

            {tab === "system" && (
              <PanelCard
                accentClass="bg-sky-50/80 dark:bg-sky-950/25"
                icon={categoryMeta.Web.icon}
                title="System"
                subtitle="API status, ELSA IP, long-term memory"
              >
                <SystemPanel wsConnected={wsConnected} elsaConnected={elsaConnected} />
              </PanelCard>
            )}

            {tab === "audit" && (
              <PanelCard
                accentClass="bg-slate-50 dark:bg-n-6/50"
                icon={file02}
                title={`Audit log${auditCount > 0 ? ` (${auditCount})` : ""}`}
                subtitle="Questions, tool runs, and routing decisions"
              >
                <AuditLog
                  messages={messages}
                  embedded
                  onDelete={onDeleteMessage}
                  onClearAll={onClearAudit}
                />
              </PanelCard>
            )}

            {tab === "sessions" && (
              <PanelCard
                accentClass="bg-emerald-50/80 dark:bg-emerald-950/25"
                icon={disc02}
                title="Chats"
                subtitle="Saved conversations — click to reopen"
              >
                <SessionsPanel
                  sessionId={sessionId || ""}
                  messages={messages}
                  processing={processing}
                  onSwitchSession={(id) => {
                    onSwitchSession?.(id);
                    if (mobile) onToggle();
                  }}
                  onNewSession={async () => {
                    const sid = await (onNewSession?.() ?? "");
                    if (mobile) onToggle();
                    return sid;
                  }}
                  onDeleteSession={onDeleteSession}
                  onClearShortTerm={onClearShortTerm || onClearAudit}
                />
              </PanelCard>
            )}
          </div>
        ) : (
          <div className="space-y-2 py-1">
            {TABS.map((t) => (
              <button
                key={t.id}
                type="button"
                title={t.label}
                onClick={() => {
                  setTab(t.id);
                  onToggle();
                }}
                className="mx-auto flex h-11 w-11 items-center justify-center rounded-xl border-default surface-raised transition hover:surface-muted"
              >
                <BrainwaveIcon src={t.icon} alt={t.label} size={22} variant="on-dark" />
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );

  if (mobile) {
    if (!open) return null;

    const mobilePanel = (
      <>
        <ToolParamDialog
          tool={paramTool}
          onClose={() => setParamTool(null)}
          onRun={(id, params) => onTool(id, params)}
        />
        <button
          type="button"
          aria-label="Close panel"
          className="fixed inset-0 z-[200] touch-manipulation bg-black/50 md:hidden"
          onClick={onToggle}
        />
        <aside className="kage-console fixed inset-y-0 left-0 z-[210] flex w-[min(36rem,96vw)] max-w-full flex-col border-r border-default surface-sidebar shadow-2xl md:hidden">
          {content}
        </aside>
      </>
    );

    if (typeof document !== "undefined") {
      return createPortal(mobilePanel, document.body);
    }
    return mobilePanel;
  }

  return (
    <>
      <ToolParamDialog
        tool={paramTool}
        onClose={() => setParamTool(null)}
        onRun={(id, params) => onTool(id, params)}
      />
      <aside
      className={`hidden h-full min-h-0 shrink-0 flex-col border-r border-default surface-sidebar transition-[width] duration-200 md:flex ${
        open
          ? "w-[min(100%,36rem)] md:w-[min(46vw,34rem)] lg:w-[min(44vw,38rem)] xl:w-[40rem]"
          : "w-16"
      }`}
    >
      {content}
    </aside>
    </>
  );
}
