"use client";

import { useCallback, useEffect, useState } from "react";
import { kageFetch } from "@/lib/config";

type Policy = "auto" | "ask" | "deny";

interface PermTool {
  tool: string;
  label: string;
  policy: Policy;
  dangerous: boolean;
}

const POLICY_HELP: Record<Policy, string> = {
  auto: "Run without asking",
  ask: "Ask before running",
  deny: "Never run",
};

function PolicyPicker({
  value,
  onChange,
}: {
  value: Policy;
  onChange: (p: Policy) => void;
}) {
  return (
    <select
      value={value}
      onChange={(e) => onChange(e.target.value as Policy)}
      className="shrink-0 rounded-md border border-default surface-raised px-2 py-1 text-[11px] font-semibold text-primary"
      title={POLICY_HELP[value]}
    >
      <option value="auto">Auto</option>
      <option value="ask">Ask</option>
      <option value="deny">Deny</option>
    </select>
  );
}

/** Models → Access: tool permissions only (sessions/memory live under Sessions tab). */
export default function AccessPanel() {
  const [tools, setTools] = useState<PermTool[]>([]);
  const [def, setDef] = useState<Policy>("ask");

  const loadPerms = useCallback(async () => {
    try {
      const res = await kageFetch("permissions");
      if (!res.ok) return;
      const data = await res.json();
      setTools(data.tools ?? []);
      setDef((data.default as Policy) || "ask");
    } catch {
      /* offline */
    }
  }, []);

  useEffect(() => {
    loadPerms();
  }, [loadPerms]);

  const setPolicy = async (tool: string, policy: Policy) => {
    setTools((prev) =>
      prev.map((t) => (t.tool === tool ? { ...t, policy } : t)),
    );
    await kageFetch("permissions", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ tool, policy }),
    });
  };

  const setDefault = async (policy: Policy) => {
    setDef(policy);
    await kageFetch("permissions", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ default: policy }),
    });
  };

  return (
    <div className="space-y-3">
      <div className="rounded-xl border border-default surface-muted p-3 sm:p-4">
        <h4 className="font-code text-[10px] font-bold uppercase tracking-wider text-primary">
          Tool access
        </h4>
        <p className="mt-1 text-xs leading-relaxed text-muted">
          Per-tool policy when the agent wants to run something. Sessions and
          memory are under the Sessions tab.
        </p>
        <div className="mt-3 space-y-2">
          <div className="flex items-center justify-between gap-2 rounded-lg border border-default surface-raised px-3 py-2">
            <span className="text-xs font-semibold text-primary">Default</span>
            <PolicyPicker value={def} onChange={setDefault} />
          </div>
          {tools.map((t) => (
            <div
              key={t.tool}
              className="flex items-center justify-between gap-2 rounded-lg border border-default surface-raised px-3 py-2"
            >
              <span
                className="min-w-0 truncate text-xs text-primary"
                title={t.tool}
              >
                {t.label}
                {t.dangerous && (
                  <span className="ml-1 text-amber-600" title="Sensitive">
                    ⚠
                  </span>
                )}
              </span>
              <PolicyPicker
                value={t.policy}
                onChange={(p) => setPolicy(t.tool, p)}
              />
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
