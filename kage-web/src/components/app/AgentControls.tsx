"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import AccessPanel from "@/components/app/AccessPanel";
import McpStorePanel from "@/components/app/McpStorePanel";
import SkillsStorePanel from "@/components/app/SkillsStorePanel";
import { fetchProviderModels, kageFetch } from "@/lib/config";
import type { ChatMessage } from "@/lib/types/kage";

interface ModelDetail {
  id: string;
  supports_tools: boolean;
  parameters?: string[];
}

type TaskKind = "main" | "router" | "vision" | "medical";

interface TaskSlot {
  provider: string;
  model: string;
}

interface ProviderInfo {
  active: {
    provider?: string;
    main_model?: string;
    router_model?: string;
    vision_model?: string;
    medical_model?: string;
  };
  routing?: Record<TaskKind, TaskSlot>;
  status: Record<
    string,
    { available: boolean; active: boolean; local?: boolean; tools_per_model: boolean }
  >;
  settings: Record<
    string,
    {
      base_url?: string;
      models?: string[];
      has_key?: boolean;
      key_preview?: string;
      local?: boolean;
      main_model?: string;
      router_model?: string;
      vision_model?: string;
      medical_model?: string;
    }
  >;
  selected?: Record<
    string,
    {
      main_model?: string;
      router_model?: string;
      vision_model?: string;
      medical_model?: string;
    }
  >;
  defaults?: Record<
    string,
    {
      main_model?: string;
      router_model?: string;
      vision_model?: string;
      medical_model?: string;
    }
  >;
  models: Record<string, ModelDetail[]>;
  model_counts?: Record<string, { shown: number; tools_only: boolean }>;
  active_supports_tools: boolean;
}

interface SkillInfo {
  name: string;
  description: string;
  tools: string[];
  tool_count: number;
}

interface McpServer {
  name: string;
  transport: string;
  enabled: boolean;
  connected: boolean;
  error?: string;
  hint?: string;
  url?: string;
  command?: string;
  tools: number;
}

const PROVIDER_LABELS: Record<string, string> = {
  ollama: "Ollama",
  gemini: "Gemini",
  openrouter: "OpenRouter",
  nvidia: "NVIDIA NIM",
};

const TASK_META: {
  id: TaskKind;
  title: string;
  subtitle: string;
  badge: string;
}[] = [
  {
    id: "main",
    title: "Agent loop",
    subtitle: "Chat, tools, ReAct reasoning",
    badge: "Main",
  },
  {
    id: "router",
    title: "Intent router",
    subtitle: "Fast route / model hint",
    badge: "Router",
  },
  {
    id: "vision",
    title: "Vision / camera",
    subtitle: "Photos & live scene",
    badge: "Vision",
  },
  {
    id: "medical",
    title: "Health guidance",
    subtitle: "Guarded medical answers",
    badge: "Health",
  },
];

const EMPTY_ROUTING: Record<TaskKind, TaskSlot> = {
  main: { provider: "ollama", model: "qwen3:8b" },
  router: { provider: "ollama", model: "qwen3:8b" },
  vision: { provider: "ollama", model: "llava:latest" },
  medical: { provider: "ollama", model: "medllama2:7b" },
};

const inputCls =
  "w-full min-w-0 rounded-lg border-default surface px-3 py-2.5 text-sm text-primary outline-none focus:border-color-1";
const btnCls =
  "kage-btn-solid rounded-lg px-3 py-2.5 text-xs font-semibold disabled:opacity-50";
const labelCls =
  "block text-[10px] font-bold uppercase tracking-wider text-muted mb-1";

function Section({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle?: string;
  children: React.ReactNode;
}) {
  return (
    <div className="rounded-xl border-default surface-muted p-3 sm:p-4">
      <h4 className="font-code text-[10px] font-bold uppercase tracking-wider text-primary">
        {title}
      </h4>
      {subtitle && <p className="mt-1 text-xs leading-relaxed text-muted">{subtitle}</p>}
      <div className="mt-3 space-y-3">{children}</div>
    </div>
  );
}

function pickModelForProvider(
  info: ProviderInfo,
  provider: string,
  kind: TaskKind,
  catalog: ModelDetail[],
): string {
  const defaults = info.defaults?.[provider];
  const key = `${kind}_model` as keyof NonNullable<ProviderInfo["defaults"]>[string];
  const preferred = (defaults?.[key] as string) || "";
  if (preferred && catalog.some((m) => m.id === preferred)) return preferred;
  const toolPick = catalog.find((m) => m.supports_tools);
  if (toolPick) return toolPick.id;
  if (catalog[0]?.id) return catalog[0].id;
  // Never reuse an Ollama-style tag on cloud providers.
  if (provider === "nvidia" || provider === "openrouter") {
    return preferred || "";
  }
  return preferred || "";
}

function resolveCatalog(
  provider: string,
  catalogs: Record<string, ModelDetail[]>,
  info: ProviderInfo | null,
): ModelDetail[] {
  const loaded = catalogs[provider];
  if (loaded && loaded.length > 0) return loaded;
  const bundled = info?.models?.[provider];
  if (bundled && bundled.length > 0) return bundled;
  return loaded ?? [];
}

function seedRouting(
  info: ProviderInfo,
  catalogs: Record<string, ModelDetail[]>,
): Record<TaskKind, TaskSlot> {
  const out = { ...EMPTY_ROUTING };
  for (const task of TASK_META) {
    const fromApi = info.routing?.[task.id];
    const provider = fromApi?.provider || info.active.provider || "ollama";
    const catalog = resolveCatalog(provider, catalogs, info);
    if (fromApi?.provider && fromApi?.model) {
      const valid =
        catalog.length === 0 || catalog.some((m) => m.id === fromApi.model);
      out[task.id] = {
        provider: fromApi.provider,
        model: valid
          ? fromApi.model
          : pickModelForProvider(info, fromApi.provider, task.id, catalog),
      };
      continue;
    }
    out[task.id] = {
      provider,
      model: pickModelForProvider(info, provider, task.id, catalog),
    };
  }
  return out;
}

const PROVIDER_META: Record<
  string,
  { label: string; accent: string; chip: string }
> = {
  ollama: {
    label: "Ollama",
    accent: "border-slate-300 bg-slate-50 dark:border-[var(--kage-border)] dark:bg-[var(--kage-bg-muted)]",
    chip: "bg-slate-200 text-slate-800 dark:bg-[var(--kage-bg-raised)] dark:text-[var(--kage-text-secondary)]",
  },
  gemini: {
    label: "Gemini",
    accent: "border-sky-200 bg-sky-50/80 dark:border-sky-900/50 dark:bg-sky-950/30",
    chip: "bg-sky-100 text-sky-900 dark:bg-sky-950 dark:text-sky-200",
  },
  openrouter: {
    label: "OpenRouter",
    accent: "border-violet-200 bg-violet-50/80 dark:border-violet-900/50 dark:bg-violet-950/30",
    chip: "bg-violet-100 text-violet-900 dark:bg-violet-950 dark:text-violet-200",
  },
  nvidia: {
    label: "NVIDIA NIM",
    accent: "border-emerald-200 bg-emerald-50/80 dark:border-emerald-900/50 dark:bg-emerald-950/30",
    chip: "bg-emerald-100 text-emerald-900 dark:bg-emerald-950 dark:text-emerald-200",
  },
};

function filterModels(models: ModelDetail[], query: string): ModelDetail[] {
  const q = query.trim().toLowerCase();
  if (!q) return models;
  const starts = models.filter((m) => m.id.toLowerCase().startsWith(q));
  const contains = models.filter(
    (m) => !m.id.toLowerCase().startsWith(q) && m.id.toLowerCase().includes(q),
  );
  return [...starts, ...contains];
}

// --------------------------------------------------------------------------- //
// Model picker — compact selected pill that expands into a search + list
// --------------------------------------------------------------------------- //
function ModelPicker({
  value,
  models,
  loading,
  provider,
  onChange,
}: {
  value: string;
  models: ModelDetail[];
  loading?: boolean;
  provider: string;
  onChange: (v: string) => void;
}) {
  const [expanded, setExpanded] = useState(false);
  const [query, setQuery] = useState("");

  useEffect(() => {
    setQuery("");
    setExpanded(false);
  }, [provider]);

  const filtered = filterModels(models, query);
  const selected = models.find((m) => m.id === value);

  if (loading) {
    return (
      <div className="h-10 animate-pulse rounded-lg bg-slate-100 dark:bg-[var(--kage-bg-muted)]" />
    );
  }

  if (models.length === 0) {
    return (
      <div className="rounded-lg border border-dashed border-default px-3 py-3 text-center text-xs text-muted">
        No models available
      </div>
    );
  }

  if (!expanded) {
    return (
      <button
        type="button"
        onClick={() => setExpanded(true)}
        className="flex w-full items-center gap-2 rounded-lg border-default surface px-3 py-2.5 text-left transition hover:border-color-1"
      >
        <span className="min-w-0 flex-1 truncate text-sm text-primary">
          {value || "Select a model…"}
        </span>
        {selected?.supports_tools && (
          <span className="shrink-0 rounded bg-emerald-100 px-1.5 py-0.5 text-[9px] font-bold uppercase text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300">
            tools
          </span>
        )}
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" className="shrink-0 text-muted" aria-hidden>
          <path d="m6 9 6 6 6-6" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </button>
    );
  }

  return (
    <div className="overflow-hidden rounded-lg border border-color-1/40 surface shadow-sm">
      <div className="relative border-b border-default">
        <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" aria-hidden>
            <path d="M21 21l-4.3-4.3M10.5 18a7.5 7.5 0 1 1 0-15 7.5 7.5 0 0 1 0 15Z" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
          </svg>
        </span>
        <input
          autoFocus
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder={`Search ${models.length} models…`}
          className="w-full bg-transparent py-2.5 pl-9 pr-9 text-sm text-primary outline-none"
          autoComplete="off"
          spellCheck={false}
        />
        <button
          type="button"
          onClick={() => setExpanded(false)}
          className="absolute right-2 top-1/2 -translate-y-1/2 rounded p-1 text-muted hover:text-primary"
          aria-label="Close"
        >
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" aria-hidden>
            <path d="M18 6 6 18M6 6l12 12" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
          </svg>
        </button>
      </div>

      <ul className="max-h-52 overflow-y-auto overscroll-contain">
        {filtered.length === 0 ? (
          <li className="px-3 py-4 text-center text-xs text-muted">No models match “{query}”</li>
        ) : (
          filtered.map((m) => {
            const picked = m.id === value;
            return (
              <li key={m.id}>
                <button
                  type="button"
                  onClick={() => {
                    onChange(m.id);
                    setExpanded(false);
                  }}
                  className={`flex w-full items-center justify-between gap-2 border-b border-default/40 px-3 py-2 text-left text-xs last:border-0 ${
                    picked
                      ? "bg-color-1/15 font-semibold text-primary"
                      : "text-secondary hover:bg-slate-50 hover:text-primary dark:hover:bg-n-7"
                  }`}
                >
                  <span className="flex min-w-0 items-center gap-2">
                    {picked && (
                      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" className="shrink-0 text-color-1" aria-hidden>
                        <path d="M20 6 9 17l-5-5" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
                      </svg>
                    )}
                    <span className="min-w-0 truncate">{m.id}</span>
                  </span>
                  {m.supports_tools && (
                    <span className="shrink-0 rounded bg-emerald-100 px-1.5 py-0.5 text-[9px] font-bold uppercase text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300">
                      tools
                    </span>
                  )}
                </button>
              </li>
            );
          })
        )}
      </ul>

      <div className="border-t border-default surface-muted px-3 py-1.5 text-[10px] text-muted">
        {filtered.length} of {models.length} models
      </div>
    </div>
  );
}

// --------------------------------------------------------------------------- //
// Hybrid ecosystem — per-task provider + model
// --------------------------------------------------------------------------- //
function ProvidersSection() {
  const [info, setInfo] = useState<ProviderInfo | null>(null);
  const [modelCatalogs, setModelCatalogs] = useState<Record<string, ModelDetail[]>>({});
  const [catalogLoading, setCatalogLoading] = useState<Record<string, boolean>>({});
  const [catalogErrors, setCatalogErrors] = useState<Record<string, string>>({});
  const [routing, setRouting] = useState<Record<TaskKind, TaskSlot>>(EMPTY_ROUTING);
  const [ollamaUrl, setOllamaUrl] = useState("http://localhost:11434");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [dirty, setDirty] = useState(false);
  const [bootLoading, setBootLoading] = useState(true);

  const loadAllCatalogs = useCallback(async (providers: string[], refresh = false) => {
    const out: Record<string, ModelDetail[]> = {};
    await Promise.all(
      providers.map(async (provider) => {
        setCatalogLoading((p) => ({ ...p, [provider]: true }));
        setCatalogErrors((p) => {
          const next = { ...p };
          delete next[provider];
          return next;
        });
        const { models, error } = await fetchProviderModels(provider, refresh);
        out[provider] = models;
        if (error) {
          setCatalogErrors((p) => ({ ...p, [provider]: error }));
        }
        setCatalogLoading((p) => ({ ...p, [provider]: false }));
      }),
    );
    setModelCatalogs((prev) => ({ ...prev, ...out }));
    return out;
  }, []);

  const load = useCallback(async () => {
    setBootLoading(true);
    setErr(null);
    try {
      const res = await kageFetch("providers");
      if (!res.ok) {
        setErr(`API error ${res.status} — is kage-api running on port 8000?`);
        setInfo(null);
        return;
      }
      const data = (await res.json()) as ProviderInfo;
      setInfo(data);
      setOllamaUrl(data.settings?.ollama?.base_url || "http://localhost:11434");
      setDirty(false);

      const names = Object.keys(data.status ?? {});
      const catalogs = await loadAllCatalogs(names);
      setRouting(seedRouting(data, catalogs));
    } catch {
      setErr("Could not reach KAGE API.");
      setInfo(null);
    } finally {
      setBootLoading(false);
    }
  }, [loadAllCatalogs]);

  useEffect(() => {
    void load();
  }, [load]);

  const catalogFor = (provider: string): ModelDetail[] =>
    modelCatalogs[provider] ?? [];

  const setTaskProvider = (kind: TaskKind, provider: string) => {
    if (!info) return;
    const catalog = catalogFor(provider);
    const model = pickModelForProvider(info, provider, kind, catalog);
    setRouting((r) => ({ ...r, [kind]: { provider, model } }));
    setDirty(true);
    setMsg(null);
    setErr(null);
    if (!catalog.length && !catalogLoading[provider]) {
      void loadAllCatalogs([provider]);
    }
  };

  const setTaskModel = (kind: TaskKind, model: string) => {
    setRouting((r) => ({ ...r, [kind]: { ...r[kind], model } }));
    setDirty(true);
    setMsg(null);
    setErr(null);
  };

  const applyProviderToAll = (provider: string) => {
    if (!info) return;
    const catalog = catalogFor(provider);
    const next = { ...routing };
    for (const task of TASK_META) {
      next[task.id] = {
        provider,
        model: pickModelForProvider(info, provider, task.id, catalog),
      };
    }
    setRouting(next);
    setDirty(true);
    setMsg(null);
    setErr(null);
  };

  const refreshCloudCatalogs = () => {
    void loadAllCatalogs(["openrouter", "nvidia"], true);
    setMsg("Refreshing cloud models…");
    setErr(null);
  };

  const save = async () => {
    setBusy(true);
    setMsg(null);
    setErr(null);
    try {
      const payload: Record<string, unknown> = {
        routing,
        provider: routing.main.provider,
        main_model: routing.main.model,
        router_model: routing.router.model,
        vision_model: routing.vision.model,
        medical_model: routing.medical.model,
      };
      if (ollamaUrl.trim()) {
        payload.base_url = ollamaUrl.trim();
        await kageFetch("providers/key", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ provider: "ollama", base_url: ollamaUrl.trim() }),
        });
      }
      const res = await kageFetch("providers", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok || data.ok === false) {
        setErr(data.error || `Save failed (${res.status})`);
        return;
      }
      setMsg("Saved.");
      setDirty(false);
      await load();
    } catch {
      setErr("Could not reach the API.");
    } finally {
      setBusy(false);
    }
  };

  if (bootLoading) {
    return (
      <div className="space-y-3">
        <div className="h-4 w-40 animate-pulse rounded bg-slate-100 dark:bg-[var(--kage-bg-muted)]" />
        <div className="flex flex-wrap gap-2">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="h-7 w-24 animate-pulse rounded-full bg-slate-100 dark:bg-[var(--kage-bg-muted)]" />
          ))}
        </div>
        {[1, 2].map((i) => (
          <div key={i} className="h-32 animate-pulse rounded-xl bg-slate-100 dark:bg-[var(--kage-bg-muted)]" />
        ))}
        <p className="text-center text-xs text-muted">Loading model catalogs…</p>
      </div>
    );
  }

  if (!info) {
    return (
      <div className="rounded-xl border-default surface-muted p-4 text-sm text-rose-700 dark:text-rose-300">
        {err || "Could not load provider settings."}
      </div>
    );
  }

  const catalogSummary = Object.keys(info.status).map((p) => {
    const meta = PROVIDER_META[p] ?? { label: p, chip: "bg-slate-100 text-slate-700" };
    const n = catalogFor(p).length;
    const loading = catalogLoading[p];
    return (
      <span
        key={p}
        className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[10px] font-semibold ${meta.chip}`}
      >
        {meta.label}
        <span className="opacity-70">{loading ? "…" : n}</span>
      </span>
    );
  });

  const main = routing.main;
  const mainCatalog = catalogFor(main.provider);
  const mainTools = mainCatalog.find((m) => m.id === main.model)?.supports_tools;
  const usesLocal = Object.values(routing).some((s) => s.provider === "ollama");
  const mainOffline = info.status[main.provider] && !info.status[main.provider].available;

  return (
    <div className="space-y-5">
      <div className="rounded-xl border-default bg-gradient-to-br from-slate-50 to-white p-4 dark:from-n-7/40 dark:to-n-8/20">
        <div className="flex items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold text-primary">Model routing</h3>
            <p className="text-[11px] text-muted">Assign a provider &amp; model to each task</p>
          </div>
          <button
            type="button"
            onClick={refreshCloudCatalogs}
            className="shrink-0 rounded-lg border-default px-2.5 py-1.5 text-[11px] font-semibold text-secondary transition hover:text-primary"
          >
            ↻ Refresh
          </button>
        </div>
        <div className="mt-3 flex flex-wrap gap-1.5">{catalogSummary}</div>
      </div>

      {err && (
        <p className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-200">
          {err}
        </p>
      )}

      {mainOffline && (
        <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900 dark:border-amber-800/50 dark:bg-amber-950/30 dark:text-amber-200">
          {PROVIDER_LABELS[main.provider]} looks offline.
        </p>
      )}

      {!mainTools && main.provider === "ollama" && (
        <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900 dark:border-amber-800/50 dark:bg-amber-950/30 dark:text-amber-200">
          Main Ollama model may not support tools — use qwen3:8b or a cloud provider.
        </p>
      )}

      <div className="space-y-3">
        {TASK_META.map((task) => {
          const slot = routing[task.id];
          const catalog = catalogFor(slot.provider);
          const loading = catalogLoading[slot.provider];
          const pmeta = PROVIDER_META[slot.provider] ?? PROVIDER_META.ollama;
          return (
            <div key={task.id} className="rounded-xl border-default surface p-3.5 sm:p-4">
              <div className="mb-3 flex items-center justify-between gap-2">
                <div className="min-w-0">
                  <p className="text-sm font-semibold text-primary">{task.title}</p>
                  <p className="truncate text-[11px] text-muted">{task.subtitle}</p>
                </div>
                <span className={`shrink-0 rounded-full px-2 py-0.5 text-[10px] font-semibold ${pmeta.chip}`}>
                  {pmeta.label}
                </span>
              </div>

              <div className="mb-3 grid grid-cols-2 gap-1.5 sm:grid-cols-4">
                {Object.keys(info.status).map((name) => {
                  const selected = slot.provider === name;
                  const ready = info.status[name]?.available;
                  return (
                    <button
                      key={name}
                      type="button"
                      onClick={() => setTaskProvider(task.id, name)}
                      className={`flex items-center justify-center gap-1.5 rounded-lg border px-2 py-1.5 text-xs font-semibold transition ${
                        selected
                          ? "kage-chip-active border-transparent"
                          : "kage-chip"
                      }`}
                    >
                      <span
                        className={`h-1.5 w-1.5 shrink-0 rounded-full ${
                          ready ? "bg-emerald-500" : "bg-[var(--kage-border-strong)]"
                        }`}
                      />
                      <span className="truncate">{PROVIDER_LABELS[name] ?? name}</span>
                    </button>
                  );
                })}
              </div>

              <ModelPicker
                value={slot.model}
                models={catalog}
                loading={loading}
                provider={slot.provider}
                onChange={(v) => setTaskModel(task.id, v)}
              />
              {catalogErrors[slot.provider] && (
                <p className="mt-2 text-[10px] text-rose-700 dark:text-rose-300">
                  {catalogErrors[slot.provider]}
                </p>
              )}
            </div>
          );
        })}
      </div>

      <div className="rounded-xl border-default surface-muted p-3">
        <p className="mb-2 text-[10px] font-bold uppercase tracking-wider text-muted">
          Set all tasks to
        </p>
        <div className="grid grid-cols-2 gap-1.5 sm:grid-cols-4">
          {Object.keys(info.status).map((name) => (
            <button
              key={name}
              type="button"
              onClick={() => applyProviderToAll(name)}
              className="rounded-lg border border-default surface-raised px-2 py-1.5 text-[11px] font-semibold text-secondary transition hover:border-[var(--kage-accent)] hover:text-primary"
            >
              {PROVIDER_LABELS[name]}
            </button>
          ))}
        </div>
      </div>

      {usesLocal && (
        <div className="rounded-xl border-default surface-muted p-3">
          <label className={labelCls}>Ollama URL</label>
          <input
            value={ollamaUrl}
            onChange={(e) => {
              setOllamaUrl(e.target.value);
              setDirty(true);
            }}
            placeholder="http://localhost:11434"
            className={inputCls}
          />
        </div>
      )}

      <button
        type="button"
        onClick={save}
        disabled={busy || !dirty}
        className={btnCls + " w-full py-3 text-sm"}
      >
        {busy ? "Saving…" : dirty ? "Save changes" : "Saved"}
      </button>
      {msg && <p className="text-xs text-emerald-700 dark:text-emerald-300">{msg}</p>}
    </div>
  );
}


// --------------------------------------------------------------------------- //
// Skills
// --------------------------------------------------------------------------- //
function SkillsSection() {
  const [pane, setPane] = useState<"installed" | "store">("store");
  const [skills, setSkills] = useState<SkillInfo[]>([]);
  const [msg, setMsg] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  const load = useCallback(async () => {
    try {
      const res = await kageFetch("skills");
      if (res.ok) setSkills((await res.json()).skills ?? []);
    } catch {
      /* offline */
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const upload = async (file: File) => {
    setMsg("Uploading…");
    const form = new FormData();
    form.append("file", file);
    try {
      const res = await kageFetch("skills", { method: "POST", body: form });
      const data = await res.json();
      setMsg(data.ok ? `Installed “${data.name}”.` : `Error: ${data.error}`);
      if (data.ok) setPane("installed");
      load();
    } catch {
      setMsg("Upload failed.");
    }
  };

  const remove = async (name: string) => {
    await kageFetch(`skills/${encodeURIComponent(name)}`, { method: "DELETE" });
    load();
  };

  const onStoreInstalled = () => {
    setPane("installed");
    setMsg("Skill installed — it is now in the agent prompt / tools.");
    load();
  };

  return (
    <div className="space-y-3">
      <div className="flex gap-1 rounded-lg border-default surface p-0.5">
        {(
          [
            { id: "store" as const, label: "Store" },
            { id: "installed" as const, label: "Installed" },
          ]
        ).map((paneTab) => (
          <button
            key={paneTab.id}
            type="button"
            onClick={() => setPane(paneTab.id)}
            className={`flex-1 rounded-md px-2 py-1.5 text-[11px] font-semibold transition ${
              pane === paneTab.id
                ? "kage-chip-active"
                : "kage-chip"
            }`}
          >
            {paneTab.label}
          </button>
        ))}
      </div>

      {pane === "store" ? (
        <Section
          title="Skills store"
          subtitle="One-click install curated skills. No zip upload required."
        >
          <SkillsStorePanel onInstalled={onStoreInstalled} />
        </Section>
      ) : (
        <Section
          title="Installed skills"
          subtitle="Upload a SKILL.md / .zip, or manage store installs."
        >
          <input
            ref={fileRef}
            type="file"
            accept=".md,.zip"
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) upload(f);
              e.target.value = "";
            }}
          />
          <button
            type="button"
            onClick={() => fileRef.current?.click()}
            className={btnCls + " w-full"}
          >
            + Upload skill (.md or .zip)
          </button>
          {msg && <p className="text-xs text-muted">{msg}</p>}
          {skills.length === 0 ? (
            <p className="rounded-lg border border-dashed border-default px-3 py-4 text-center text-xs text-muted">
              No skills yet. Browse the Store tab to install one.
            </p>
          ) : (
            skills.map((s) => (
              <div
                key={s.name}
                className="flex items-center justify-between rounded-lg border-default surface px-3 py-2"
              >
                <div className="min-w-0">
                  <p className="truncate text-xs font-semibold text-primary">
                    {s.name}
                  </p>
                  <p className="truncate text-[10px] text-muted">
                    {s.tool_count} tool(s)
                    {s.description ? ` · ${s.description}` : ""}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => remove(s.name)}
                  className="shrink-0 text-xs font-semibold text-rose-600 hover:underline"
                >
                  Remove
                </button>
              </div>
            ))
          )}
        </Section>
      )}
    </div>
  );
}

// --------------------------------------------------------------------------- //
// MCP
// --------------------------------------------------------------------------- //
function McpSection() {
  const [pane, setPane] = useState<"installed" | "store">("store");
  const [servers, setServers] = useState<McpServer[]>([]);
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({
    name: "",
    transport: "stdio",
    command: "",
    args: "",
    url: "",
  });
  const [msg, setMsg] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const res = await kageFetch("mcp/servers");
      if (res.ok) setServers((await res.json()).servers ?? []);
    } catch {
      /* offline */
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const add = async () => {
    if (!form.name.trim()) return;
    setMsg("Connecting…");
    try {
      const res = await kageFetch("mcp/servers", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: form.name.trim(),
          transport: form.transport,
          command: form.command || undefined,
          args: form.args ? form.args.split(" ").filter(Boolean) : [],
          url: form.url || undefined,
        }),
      });
      const data = await res.json();
      setMsg(data.ok ? "Connected." : `Error: ${data.error}`);
      if (data.ok) {
        setForm({ name: "", transport: "stdio", command: "", args: "", url: "" });
        setOpen(false);
      }
      load();
    } catch {
      setMsg("Failed.");
    }
  };

  const remove = async (name: string) => {
    await kageFetch(`mcp/servers/${encodeURIComponent(name)}`, { method: "DELETE" });
    load();
  };

  const restart = async () => {
    setMsg("Restarting MCP…");
    try {
      const res = await kageFetch("mcp/restart", { method: "POST" });
      const data = await res.json();
      const servers = data.servers || [];
      const bad = servers.filter((s: { ok?: boolean }) => !s.ok);
      setMsg(
        bad.length
          ? `Restarted with issues: ${bad.map((s: { name?: string; error?: string }) => `${s.name}: ${s.error || "failed"}`).join("; ")}`
          : `Restarted — ${data.tool_count ?? 0} MCP tools live.`,
      );
      load();
    } catch {
      setMsg("Restart failed.");
    }
  };

  return (
    <div className="space-y-3">
      <div className="flex gap-1 rounded-lg border-default surface p-0.5">
        {(
          [
            { id: "store" as const, label: "Store" },
            { id: "installed" as const, label: "Installed" },
          ]
        ).map((paneTab) => (
          <button
            key={paneTab.id}
            type="button"
            onClick={() => setPane(paneTab.id)}
            className={`flex-1 rounded-md px-2 py-1.5 text-[11px] font-semibold transition ${
              pane === paneTab.id
                ? "kage-chip-active"
                : "kage-chip"
            }`}
          >
            {paneTab.label}
          </button>
        ))}
      </div>

      {pane === "store" ? (
        <Section
          title="MCP store"
          subtitle="Install Perplexity, Playwright, Firecrawl, Chrome, and more with one click."
        >
          <McpStorePanel onInstalled={load} />
        </Section>
      ) : (
        <Section
          title="Installed MCP servers"
          subtitle="Status, errors, and reconnect. The agent will explain auth/setup issues in chat."
        >
          <button type="button" onClick={() => void restart()} className={btnCls + " w-full"}>
            Restart all MCP servers
          </button>
          {servers.length === 0 && !open && (
            <p className="rounded-lg border border-dashed border-default px-3 py-4 text-center text-xs text-muted">
              No MCP servers connected. Use the Store tab to install one.
            </p>
          )}
          {servers.map((s) => (
            <div
              key={s.name}
              className="space-y-1.5 rounded-lg border-default surface px-3 py-2"
            >
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <p className="truncate text-xs font-semibold text-primary">
                    <span
                      className={s.connected ? "text-emerald-600" : "text-rose-600"}
                    >
                      {s.connected ? "● " : "○ "}
                    </span>
                    {s.name}
                  </p>
                  <p className="truncate text-[10px] text-muted">
                    {s.transport} · {s.tools} tool(s)
                    {s.connected ? " · live" : ""}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => remove(s.name)}
                  className="shrink-0 text-xs font-semibold text-rose-600 hover:underline"
                >
                  Remove
                </button>
              </div>
              {!s.connected && (s.error || s.hint) && (
                <div className="rounded-md border border-amber-200 bg-amber-50 px-2 py-1.5 text-[10px] leading-snug text-amber-900 dark:border-amber-800/50 dark:bg-amber-950/30 dark:text-amber-200">
                  {s.error && <p className="font-semibold">{s.error}</p>}
                  {s.hint && <p className="mt-0.5 whitespace-pre-wrap opacity-90">{s.hint}</p>}
                </div>
              )}
            </div>
          ))}

          {open ? (
            <div className="space-y-2 rounded-lg border-default surface p-3">
              <div>
                <label className={labelCls}>Name</label>
                <input
                  value={form.name}
                  onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))}
                  placeholder="e.g. filesystem"
                  className={inputCls}
                />
              </div>
              <div>
                <label className={labelCls}>Connection</label>
                <select
                  value={form.transport}
                  onChange={(e) =>
                    setForm((f) => ({ ...f, transport: e.target.value }))
                  }
                  className={inputCls}
                >
                  <option value="stdio">Local command (stdio)</option>
                  <option value="http">Remote URL (streamable-http)</option>
                </select>
              </div>
              {form.transport === "stdio" ? (
                <>
                  <div>
                    <label className={labelCls}>Command</label>
                    <input
                      value={form.command}
                      onChange={(e) =>
                        setForm((f) => ({ ...f, command: e.target.value }))
                      }
                      placeholder="npx"
                      className={inputCls}
                    />
                  </div>
                  <div>
                    <label className={labelCls}>Arguments</label>
                    <input
                      value={form.args}
                      onChange={(e) =>
                        setForm((f) => ({ ...f, args: e.target.value }))
                      }
                      placeholder="-y @modelcontextprotocol/server-filesystem /path"
                      className={inputCls}
                    />
                  </div>
                </>
              ) : (
                <div>
                  <label className={labelCls}>URL</label>
                  <input
                    value={form.url}
                    onChange={(e) => setForm((f) => ({ ...f, url: e.target.value }))}
                    placeholder="https://server.example.com/mcp"
                    className={inputCls}
                  />
                </div>
              )}
              <div className="flex gap-2">
                <button type="button" onClick={add} className={btnCls + " flex-1"}>
                  Connect
                </button>
                <button
                  type="button"
                  onClick={() => setOpen(false)}
                  className="rounded-lg border-default px-3 py-2 text-xs font-semibold text-secondary"
                >
                  Cancel
                </button>
              </div>
            </div>
          ) : (
            <button
              type="button"
              onClick={() => setOpen(true)}
              className={btnCls + " w-full"}
            >
              + Add MCP server manually
            </button>
          )}
          {msg && <p className="text-xs text-muted">{msg}</p>}
        </Section>
      )}
    </div>
  );
}

export interface AgentControlsProps {
  /** @deprecated Sessions moved to Sessions sidebar tab */
  sessionId?: string;
  messages?: ChatMessage[];
  onSwitchSession?: (id: string) => void;
  onNewSession?: () => void | Promise<string>;
  onDeleteSession?: (id: string) => void | Promise<void>;
  onClearShortTerm?: () => void | Promise<void>;
}

const RAIL_TABS = [
  { id: "models" as const, label: "Routing", short: "Route" },
  { id: "skills" as const, label: "Skills", short: "Skills" },
  { id: "mcp" as const, label: "MCP", short: "MCP" },
  { id: "permissions" as const, label: "Access", short: "Access" },
];

export default function AgentControls(_props: AgentControlsProps = {}) {
  const [tab, setTab] = useState<(typeof RAIL_TABS)[number]["id"]>("models");

  return (
    <div className="flex min-h-[22rem] gap-0 overflow-hidden rounded-xl border border-default surface-raised">
      <nav
        className="flex w-14 shrink-0 flex-col gap-0.5 border-r border-default surface-muted py-2"
        aria-label="Models sections"
      >
        {RAIL_TABS.map((t) => {
          const active = tab === t.id;
          return (
            <button
              key={t.id}
              type="button"
              title={t.label}
              onClick={() => setTab(t.id)}
              className={`mx-1 flex flex-col items-center gap-0.5 rounded-lg px-1 py-2 text-[9px] font-bold uppercase tracking-wide transition ${
                active
                  ? "kage-chip-active"
                  : "text-muted hover:bg-black/5 hover:text-primary dark:hover:bg-white/5"
              }`}
            >
              <span className="leading-none">{t.short}</span>
            </button>
          );
        })}
      </nav>

      <div className="min-w-0 flex-1 space-y-3 overflow-y-auto p-3">
        {tab === "models" && <ProvidersSection />}
        {tab === "skills" && <SkillsSection />}
        {tab === "mcp" && <McpSection />}
        {tab === "permissions" && <AccessPanel />}
      </div>
    </div>
  );
}
