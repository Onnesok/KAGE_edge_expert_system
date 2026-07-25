"use client";

import { useEffect, useState } from "react";
import type { ToolParamField, WebToolDefinition } from "@/lib/tool-definitions";

interface ToolParamDialogProps {
  tool: WebToolDefinition | null;
  onClose: () => void;
  onRun: (toolId: string, params: Record<string, string>) => void;
}

function defaultValues(tool: WebToolDefinition): Record<string, string> {
  const values: Record<string, string> = {};
  for (const field of tool.params) {
    values[field.name] = field.default ?? "";
  }
  return values;
}

function FieldInput({
  field,
  value,
  onChange,
}: {
  field: ToolParamField;
  value: string;
  onChange: (v: string) => void;
}) {
  const common =
    "w-full rounded-lg border-default surface px-3 py-2 text-sm text-primary outline-none focus:border-n-3 dark:focus:border-n-5";

  if (field.type === "textarea") {
    return (
      <textarea
        rows={4}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className={common}
        placeholder={field.label}
      />
    );
  }

  return (
    <input
      type={field.type === "number" ? "number" : field.type === "url" ? "url" : "text"}
      value={value}
      onChange={(e) => onChange(e.target.value)}
      className={common}
      placeholder={field.label}
    />
  );
}

export default function ToolParamDialog({ tool, onClose, onRun }: ToolParamDialogProps) {
  const [values, setValues] = useState<Record<string, string>>({});

  useEffect(() => {
    if (tool) setValues(defaultValues(tool));
  }, [tool]);

  if (!tool) return null;

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    for (const field of tool.params) {
      if (field.required && !values[field.name]?.trim()) {
        return;
      }
    }
    onRun(tool.id, values);
    onClose();
  };

  return (
    <div className="fixed inset-0 z-[60] flex items-end justify-center bg-n-8/40 p-4 sm:items-center">
      <button type="button" aria-label="Close" className="absolute inset-0" onClick={onClose} />
      <form
        onSubmit={handleSubmit}
        className="relative z-10 w-full max-w-md rounded-2xl border-default surface-raised p-5 shadow-xl"
      >
        <h3 className="font-code text-xs font-bold uppercase tracking-wider text-primary">
          {tool.label}
        </h3>
        {tool.description && (
          <p className="mt-1 text-xs text-muted">{tool.description}</p>
        )}

        <div className="mt-4 space-y-3">
          {tool.params.map((field) => (
            <label key={field.name} className="block">
              <span className="mb-1 block text-xs font-medium text-secondary">
                {field.label}
                {field.required && " *"}
              </span>
              <FieldInput
                field={field}
                value={values[field.name] ?? ""}
                onChange={(v) => setValues((prev) => ({ ...prev, [field.name]: v }))}
              />
            </label>
          ))}
        </div>

        <div className="mt-5 flex justify-end gap-2">
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border-default px-4 py-2 text-xs font-semibold text-muted hover:text-primary"
          >
            Cancel
          </button>
          <button
            type="submit"
            className="kage-btn-solid rounded-lg px-4 py-2 text-xs font-semibold"
          >
            Run tool
          </button>
        </div>
      </form>
    </div>
  );
}
