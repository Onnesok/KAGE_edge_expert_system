"use client";

import { useState } from "react";
import AuditLog from "@/components/app/AuditLog";
import CameraPanel from "@/components/app/CameraPanel";
import SensorPanel from "@/components/app/SensorPanel";
import type { ChatMessage } from "@/lib/types/kage";

type Tab = "sensors" | "camera" | "audit";

interface MobilePanelTabsProps {
  messages: ChatMessage[];
  onCameraAction: (
    action: "start_stream" | "stop_stream" | "take_photo" | "analyze_frame",
    prompt?: string,
  ) => void;
}

const tabs: { id: Tab; label: string }[] = [
  { id: "sensors", label: "Sensors" },
  { id: "camera", label: "Camera" },
  { id: "audit", label: "Audit" },
];

export default function MobilePanelTabs({
  messages,
  onCameraAction,
}: MobilePanelTabsProps) {
  const [active, setActive] = useState<Tab>("sensors");

  return (
    <div className="flex min-h-0 flex-col border-t border-default surface md:hidden">
      <div className="flex shrink-0 gap-1 overflow-x-auto border-b border-default px-3 py-2">
        {tabs.map((tab) => (
          <button
            key={tab.id}
            type="button"
            onClick={() => setActive(tab.id)}
            className={`shrink-0 rounded-full border px-4 py-2 font-code text-[10px] font-bold uppercase tracking-wider transition ${
              active === tab.id
                ? "border-default surface-muted text-primary"
                : "border-transparent text-muted"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>
      <div className="max-h-[36vh] min-h-[10rem] overflow-y-auto p-3 chat-scroll">
        {active === "sensors" && <SensorPanel />}
        {active === "camera" && (
          <CameraPanel onCameraAction={onCameraAction} />
        )}
        {active === "audit" && <AuditLog messages={messages} />}
      </div>
    </div>
  );
}
