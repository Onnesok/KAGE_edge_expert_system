"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import AppHeader from "@/components/app/AppHeader";
import ChatPanel from "@/components/app/ChatPanel";
import ConsoleSidebar from "@/components/app/ConsoleSidebar";
import ButtonGradient from "@/components/brainwave/assets/svg/ButtonGradient";
import { useKageSocket } from "@/hooks/useKageSocket";
import { useVoiceChat } from "@/hooks/useVoiceChat";
import { useIsMobile } from "@/hooks/useIsMobile";
import { useKageEndpoints } from "@/hooks/useKageEndpoints";
import { kageFetch } from "@/lib/config";
import type { RouteId, SystemStatus } from "@/lib/types/kage";

export default function AppPage() {
  const {
    connected,
    messages,
    processing,
    statusText,
    sendChat,
    sendTool,
    stop,
    pendingPermission,
    respondPermission,
    clearHistory,
    deleteMessage,
    clearAuditEntries,
    sessionId,
    switchSession,
    newSession,
    deleteSession,
    sendVoiceSet,
    setVoiceModeCallback,
  } = useKageSocket();

  const lastSpokenRef = useRef("");

  const handleVoiceTranscript = useCallback(
    (text: string) => {
      sendChat(text);
    },
    [sendChat],
  );

  const {
    voiceMode,
    listening,
    supported: voiceSupported,
    setVoiceModeEnabled,
    startListening,
    speak,
    stopSpeaking,
  } = useVoiceChat(handleVoiceTranscript);

  useEffect(() => {
    setVoiceModeCallback(setVoiceModeEnabled);
    return () => setVoiceModeCallback(null);
  }, [setVoiceModeCallback, setVoiceModeEnabled]);

  const handleVoiceToggle = useCallback(() => {
    const next = !voiceMode;
    setVoiceModeEnabled(next);
    sendVoiceSet(next);
  }, [voiceMode, setVoiceModeEnabled, sendVoiceSet]);

  useEffect(() => {
    if (!voiceMode || processing || listening) return;
    const timer = window.setTimeout(() => startListening(), 500);
    return () => window.clearTimeout(timer);
  }, [voiceMode, processing, listening, startListening]);

  useEffect(() => {
    if (!voiceMode || processing) return;
    const last = [...messages]
      .reverse()
      .find((m) => m.role === "assistant" && m.content.trim());
    if (!last || last.content === lastSpokenRef.current) return;
    lastSpokenRef.current = last.content;
    speak(last.content);
  }, [messages, processing, voiceMode, speak]);

  const handleSpeak = useCallback(
    (text: string) => speak(text, { force: true }),
    [speak],
  );

  const handleRegenerate = useCallback(() => {
    if (processing) return;
    const lastUser = [...messages].reverse().find((m) => m.role === "user" && m.content.trim());
    if (!lastUser) return;
    sendChat(lastUser.content);
  }, [messages, processing, sendChat]);

  const { wsUrl } = useKageEndpoints();
  const isMobile = useIsMobile();

  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [elsaLive, setElsaLive] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false);
  const [apiReachable, setApiReachable] = useState<boolean | null>(null);

  // Fresh blank chat on visit (local id only — saved after first message).
  // Past chats live under Sessions and open on tap.

  useEffect(() => {
    const poll = async () => {
      try {
        const [healthRes, statusRes, sensorRes] = await Promise.all([
          kageFetch("health"),
          kageFetch("status"),
          kageFetch("sensors/latest"),
        ]);

        setApiReachable(healthRes.ok);

        if (statusRes.ok) {
          setStatus(await statusRes.json());
        } else if (!healthRes.ok) {
          setStatus(null);
        }

        if (sensorRes.ok) {
          const sensor = await sensorRes.json();
          setElsaLive(
            Boolean(
              sensor.connected ??
                (sensor.source === "live" ||
                  (!sensor.mock && sensor.source !== "mock")),
            ),
          );
        }
      } catch {
        setApiReachable(false);
      }
    };
    poll();
    const interval = setInterval(poll, 5000);
    return () => clearInterval(interval);
  }, []);

  const elsaConnected = elsaLive || Boolean(status?.elsa_connected);

  const activeRoute = useMemo(() => {
    const last = [...messages].reverse().find((m) => m.route);
    return last?.route as RouteId | undefined;
  }, [messages]);

  const handleCamera = useCallback(
    (
      action: "start_stream" | "stop_stream" | "take_photo" | "analyze_frame",
      prompt?: string,
    ) => {
      const ws = new WebSocket(wsUrl);
      ws.onopen = () => {
        ws.send(JSON.stringify({ type: "camera", action, prompt }));
        ws.close();
      };
    },
    [wsUrl],
  );

  const handleTool = useCallback(
    (id: string, params?: Record<string, string>) => {
      sendTool(id, params ?? {});
    },
    [sendTool],
  );

  return (
    <div className="kage-console flex h-dvh flex-col overflow-hidden surface">
      <AppHeader
        connected={connected}
        elsaConnected={elsaConnected}
        activeRoute={activeRoute}
        onToggleTools={() => setMobileSidebarOpen((v) => !v)}
        toolsOpen={mobileSidebarOpen}
      />

      {apiReachable === false && (
        <div className="shrink-0 border-b border-default surface-muted px-4 py-2.5 text-center text-sm text-secondary">
          KAGE API offline — open{" "}
          <strong className="text-primary">{status?.web_ui ?? "http://YOUR_PC_IP:3000/app"}</strong> on your phone
          (same Wi‑Fi). Only port <strong className="text-primary">3000</strong> needs firewall access.
        </div>
      )}

      <div className="flex min-h-0 flex-1 overflow-hidden">
        {isMobile && (
          <ConsoleSidebar
            mobile
            open={mobileSidebarOpen}
            onToggle={() => setMobileSidebarOpen(false)}
            onTool={(id, params) => {
              handleTool(id, params);
              setMobileSidebarOpen(false);
            }}
            onCameraAction={handleCamera}
            messages={messages}
            processing={processing}
            wsConnected={connected}
            elsaConnected={elsaConnected}
            onDeleteMessage={deleteMessage}
            onClearAudit={clearAuditEntries}
            sessionId={sessionId}
            onSwitchSession={switchSession}
            onNewSession={newSession}
            onDeleteSession={deleteSession}
            onClearShortTerm={clearAuditEntries}
          />
        )}

        <div className="hidden h-full min-h-0 md:contents">
          <ConsoleSidebar
            open={sidebarOpen}
            onToggle={() => setSidebarOpen((v) => !v)}
            onTool={handleTool}
            onCameraAction={handleCamera}
            messages={messages}
            processing={processing}
            wsConnected={connected}
            elsaConnected={elsaConnected}
            onDeleteMessage={deleteMessage}
            onClearAudit={clearAuditEntries}
            sessionId={sessionId}
            onSwitchSession={switchSession}
            onNewSession={newSession}
            onDeleteSession={deleteSession}
            onClearShortTerm={clearAuditEntries}
          />
        </div>

        <main className="flex h-full min-h-0 min-w-0 flex-1 flex-col surface">
          <ChatPanel
            messages={messages}
            processing={processing}
            statusText={statusText}
            onSend={sendChat}
            onClear={clearHistory}
            onStop={stop}
            pendingPermission={pendingPermission}
            onPermission={respondPermission}
            voiceMode={voiceMode}
            voiceListening={listening}
            voiceSupported={voiceSupported}
            onVoiceToggle={handleVoiceToggle}
            onSpeak={handleSpeak}
            onStopSpeak={stopSpeaking}
            onRegenerate={handleRegenerate}
          />
        </main>
      </div>

      <ButtonGradient />
    </div>
  );
}
