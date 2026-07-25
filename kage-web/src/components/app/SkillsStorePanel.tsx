"use client";

import { useCallback, useEffect, useState } from "react";
import { kageFetch } from "@/lib/config";

interface StoreSkill {
  id: string;
  name: string;
  displayName: string;
  description: string;
  featured?: boolean;
  homepage?: string;
  installRef?: string;
}

const btnCls =
  "kage-btn-solid rounded-lg px-3 py-2 text-xs font-semibold disabled:opacity-50";
const inputCls =
  "w-full min-w-0 rounded-lg border-default surface px-3 py-2 text-sm text-primary outline-none focus:border-color-1";

export default function SkillsStorePanel({
  onInstalled,
}: {
  onInstalled?: () => void;
}) {
  const [q, setQ] = useState("");
  const [skills, setSkills] = useState<StoreSkill[]>([]);
  const [smithery, setSmithery] = useState(false);
  const [banner, setBanner] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  const load = useCallback(async (query = "") => {
    try {
      const res = await kageFetch(
        `store/skills?q=${encodeURIComponent(query)}&pageSize=40`,
      );
      const data = await res.json();
      setSkills(data.skills ?? []);
      setSmithery(Boolean(data.smithery));
      setBanner(data.message || null);
    } catch {
      setBanner("Store unreachable.");
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const install = async (s: StoreSkill) => {
    const key = s.id || s.name;
    setBusy(key);
    setMsg(null);
    try {
      const res = await kageFetch("store/skills/install", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          id: s.id,
          name: s.name,
          displayName: s.displayName,
          description: s.description,
          homepage: s.homepage,
          installRef: s.installRef,
        }),
      });
      const data = await res.json();
      if (data.ok) {
        setMsg(`Installed “${data.displayName || data.name || s.displayName}”.`);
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
          placeholder="Search skills store…"
          className={inputCls}
        />
        <button type="button" onClick={() => load(q)} className={btnCls}>
          Search
        </button>
      </div>
      {!smithery && (
        <p className="rounded-lg border border-dashed border-default px-3 py-2 text-[11px] text-muted">
          {banner ||
            "Featured skills install instantly. Add SMITHERY_API_KEY for the full registry."}
        </p>
      )}
      {msg && <p className="text-xs text-muted">{msg}</p>}
      <div className="max-h-72 space-y-2 overflow-y-auto">
        {skills.map((s) => {
          const key = s.id || s.name;
          return (
            <div
              key={key}
              className="flex items-start gap-2 rounded-lg border-default surface px-3 py-2"
            >
              <span className="mt-0.5 text-base leading-none" aria-hidden>
                ✨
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
                disabled={busy === key}
                onClick={() => install(s)}
                className={btnCls + " shrink-0"}
              >
                {busy === key ? "…" : "Install"}
              </button>
            </div>
          );
        })}
        {skills.length === 0 && (
          <p className="py-4 text-center text-xs text-muted">No skills found.</p>
        )}
      </div>
    </div>
  );
}
