"use client";

import { useCallback, useEffect, useState } from "react";
import { kageFetch } from "@/lib/config";

interface StoreMcp {
  qualifiedName: string;
  displayName: string;
  description: string;
  icon?: string;
  iconUrl?: string;
  featured?: boolean;
  source?: string;
  url?: string;
  transport?: string;
}

const btnCls =
  "kage-btn-solid rounded-lg px-3 py-2 text-xs font-semibold disabled:opacity-50";
const inputCls =
  "w-full min-w-0 rounded-lg border-default surface px-3 py-2 text-sm text-primary outline-none focus:border-color-1";

export default function McpStorePanel({ onInstalled }: { onInstalled?: () => void }) {
  const [q, setQ] = useState("");
  const [servers, setServers] = useState<StoreMcp[]>([]);
  const [smithery, setSmithery] = useState(false);
  const [banner, setBanner] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  const load = useCallback(async (query = "") => {
    try {
      const res = await kageFetch(
        `store/mcp?q=${encodeURIComponent(query)}&pageSize=40`,
      );
      const data = await res.json();
      setServers(data.servers ?? []);
      setSmithery(Boolean(data.smithery));
      setBanner(data.message || null);
    } catch {
      setBanner("Store unreachable.");
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const install = async (s: StoreMcp) => {
    setBusy(s.qualifiedName);
    setMsg(null);
    try {
      const res = await kageFetch("store/mcp/install", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          qualifiedName: s.qualifiedName,
          displayName: s.displayName,
          url: s.url,
          transport: s.transport,
        }),
      });
      const data = await res.json();
      if (data.ok) {
        setMsg(`Installed “${data.displayName || s.displayName}”.`);
        onInstalled?.();
      } else {
        setMsg(`Error: ${data.error || "install failed"}`);
      }
    } catch {
      setMsg("Install failed.");
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="space-y-3">
      <div className="flex gap-2">
        <input
          value={q}
          onChange={(e) => setQ(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") load(q);
          }}
          placeholder="Search MCP store…"
          className={inputCls}
        />
        <button type="button" onClick={() => load(q)} className={btnCls}>
          Search
        </button>
      </div>
      {!smithery && (
        <p className="rounded-lg border border-dashed border-default px-3 py-2 text-[11px] text-muted">
          {banner ||
            "Featured installs work offline. Add SMITHERY_API_KEY to .env for the full Smithery registry."}
        </p>
      )}
      {msg && <p className="text-xs text-muted">{msg}</p>}
      <div className="max-h-72 space-y-2 overflow-y-auto">
        {servers.map((s) => (
          <div
            key={s.qualifiedName}
            className="flex items-start gap-2 rounded-lg border-default surface px-3 py-2"
          >
            <span className="mt-0.5 text-base leading-none" aria-hidden>
              {s.icon || "📦"}
            </span>
            <div className="min-w-0 flex-1">
              <p className="truncate text-xs font-semibold text-primary">
                {s.displayName}
                {s.featured && (
                  <span className="ml-1 text-[10px] font-bold uppercase text-n-4">
                    Featured
                  </span>
                )}
              </p>
              <p className="mt-0.5 line-clamp-2 text-[10px] text-muted">
                {s.description}
              </p>
            </div>
            <button
              type="button"
              disabled={busy === s.qualifiedName}
              onClick={() => install(s)}
              className={btnCls + " shrink-0"}
            >
              {busy === s.qualifiedName ? "…" : "Install"}
            </button>
          </div>
        ))}
        {servers.length === 0 && (
          <p className="py-4 text-center text-xs text-muted">No servers found.</p>
        )}
      </div>
    </div>
  );
}
