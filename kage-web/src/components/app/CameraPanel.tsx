"use client";

import { useEffect, useState } from "react";
import { getKageVideoFeedUrl } from "@/lib/config";
import ConsoleActionButton from "./ConsoleActionButton";
import ConsolePanel from "./ConsolePanel";

interface CameraPanelProps {
  onCameraAction: (
    action: "start_stream" | "stop_stream" | "take_photo" | "analyze_frame",
    prompt?: string,
  ) => void;
}

export default function CameraPanel({ onCameraAction }: CameraPanelProps) {
  const [videoUrl, setVideoUrl] = useState(getKageVideoFeedUrl);

  useEffect(() => {
    setVideoUrl(getKageVideoFeedUrl());
  }, []);

  return (
    <ConsolePanel title="Camera / VLM" tag="Visual route">
      <div className="mb-4 overflow-hidden rounded-xl border-default surface-muted">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img
          src={videoUrl}
          alt="Live camera feed"
          className="aspect-video w-full object-cover"
          onError={(e) => {
            (e.target as HTMLImageElement).style.display = "none";
          }}
        />
        <div className="flex items-center justify-center py-6">
          <p className="tagline text-muted">Awaiting stream</p>
        </div>
      </div>
      <div className="flex flex-wrap gap-2">
        <ConsoleActionButton onClick={() => onCameraAction("start_stream")}>
          Start
        </ConsoleActionButton>
        <ConsoleActionButton onClick={() => onCameraAction("stop_stream")}>
          Stop
        </ConsoleActionButton>
        <ConsoleActionButton onClick={() => onCameraAction("take_photo")}>
          Capture
        </ConsoleActionButton>
        <ConsoleActionButton
          onClick={() =>
            onCameraAction(
              "analyze_frame",
              "Describe what you see in this scene for a caregiver.",
            )
          }
        >
          LLaVA
        </ConsoleActionButton>
      </div>
    </ConsolePanel>
  );
}
