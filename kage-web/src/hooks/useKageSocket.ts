"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { getKageWsUrl, kageFetch } from "@/lib/config";
import { mergeAttachments, parseAttachmentsFromText } from "@/lib/message-assets";
import type {
  ChatMessage,
  MessageAttachment,
  PermissionRequest,
  RouteId,
} from "@/lib/types/kage";

const SESSION_KEY = "kage.sessionId";

function uid() {
  return `${Date.now()}-${Math.random().toString(36).slice(2, 9)}`;
}

function loadStoredSessionId(): string {
  // Always start a fresh conversation when opening the console.
  const id = `sess-${uid()}`;
  try {
    localStorage.setItem(SESSION_KEY, id);
  } catch {
    /* ignore */
  }
  return id;
}

function persistSessionId(id: string) {
  try {
    localStorage.setItem(SESSION_KEY, id);
  } catch {
    /* ignore */
  }
}

function mapStoredMessage(raw: Record<string, unknown>): ChatMessage {
  return {
    id: String(raw.id ?? uid()),
    role: (raw.role as ChatMessage["role"]) || "assistant",
    content: String(raw.content ?? ""),
    route: raw.route as RouteId | undefined,
    routeReason: raw.routeReason as string | undefined,
    toolsUsed: raw.toolsUsed as string[] | undefined,
    toolName: raw.toolName as string | undefined,
    disclaimer: raw.disclaimer as string | null | undefined,
    attachments: raw.attachments as MessageAttachment[] | undefined,
    plan: raw.plan as ChatMessage["plan"],
    timestamp: Number(raw.timestamp ?? Date.now() / 1000),
  };
}

/**
 * Single typed-WebSocket client for the KAGE gateway.
 *
 * Streams tokens + live ReAct tool/route events, supports Stop mid-turn, and
 * surfaces inline ask-permission prompts. Falls back to REST /chat/turn when the
 * socket is unavailable. Session id + messages hydrate from persistent memory.
 */
export function useKageSocket() {
  const wsRef = useRef<WebSocket | null>(null);
  const reconnectRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const sessionIdRef = useRef<string>(
    typeof window !== "undefined" ? loadStoredSessionId() : uid(),
  );
  const assistantIdRef = useRef<string | null>(null);
  const connectedOnceRef = useRef(false);
  const hydrateGenRef = useRef(0);
  const lastHydratedRef = useRef<string | null>(null);
  const handleEventRef = useRef<(name: string, payload: Record<string, unknown>) => void>(
    () => {},
  );

  const [apiLive, setApiLive] = useState(false);
  const [wsLive, setWsLive] = useState(false);
  const connected = apiLive;
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [processing, setProcessing] = useState(false);
  const [statusText, setStatusText] = useState<string | null>(null);
  const [voiceMode, setVoiceMode] = useState(false);
  const [sessionId, setSessionId] = useState(sessionIdRef.current);
  const [pendingPermission, setPendingPermission] =
    useState<PermissionRequest | null>(null);
  const voiceCallbackRef = useRef<((enabled: boolean) => void) | null>(null);

  const pushMessage = useCallback((msg: ChatMessage) => {
    setMessages((prev) => [...prev, msg]);
  }, []);

  const updateAssistant = useCallback(
    (updater: (msg: ChatMessage) => ChatMessage) => {
      const id = assistantIdRef.current;
      if (!id) return;
      setMessages((prev) =>
        prev.map((m) => (m.id === id ? updater(m) : m)),
      );
    },
    [],
  );

  const ensureAssistant = useCallback((route?: RouteId) => {
    if (assistantIdRef.current) return;
    const id = uid();
    assistantIdRef.current = id;
    setMessages((prev) => [
      ...prev,
      {
        id,
        role: "assistant",
        content: "",
        route,
        timestamp: Date.now() / 1000,
      },
    ]);
  }, []);

  const hydrateSession = useCallback(async (sid: string) => {
    const gen = ++hydrateGenRef.current;
    try {
      const res = await kageFetch(
        `memory/sessions/${encodeURIComponent(sid)}/messages`,
      );
      const data = await res.json();
      if (gen !== hydrateGenRef.current) return;
      const stored = Array.isArray(data.messages)
        ? (data.messages as Record<string, unknown>[])
            .map(mapStoredMessage)
            .filter(
              (m) =>
                !(
                  m.role === "system" &&
                  m.content.includes("Connected to KAGE")
                ),
            )
        : [];
      setMessages(stored);
    } catch {
      if (gen !== hydrateGenRef.current) return;
      setMessages([]);
    }
  }, []);

  // --------------------------------------------------------------------- //
  // Event handling
  // --------------------------------------------------------------------- //
  const handleEvent = useCallback(
    (name: string, payload: Record<string, unknown>) => {
      switch (name) {
        case "welcome":
          if (typeof payload.session_id === "string") {
            sessionIdRef.current = payload.session_id;
            persistSessionId(payload.session_id);
            setSessionId(payload.session_id);
            // Hydrate once per session id (avoid wiping live chat on WS reconnect).
            if (lastHydratedRef.current !== payload.session_id) {
              lastHydratedRef.current = payload.session_id;
              void hydrateSession(payload.session_id);
            }
          }
          break;

        case "stream_start":
          ensureAssistant(payload.route as RouteId | undefined);
          setProcessing(true);
          break;

        case "route":
          updateAssistant((m) => ({
            ...m,
            route: (payload.route as RouteId) ?? m.route,
            routeReason: (payload.reason as string) ?? m.routeReason,
          }));
          break;

        case "token":
          ensureAssistant();
          updateAssistant((m) => ({
            ...m,
            content: m.content + String(payload.text ?? ""),
          }));
          break;

        case "status":
          setStatusText((payload.message as string) ?? null);
          break;

        case "tool_start":
          setStatusText(`Using ${payload.name ?? "tool"}…`);
          break;

        case "tool_result": {
          const toolName = String(payload.name ?? "");
          const atts = mergeAttachments(
            payload.attachments as MessageAttachment[] | undefined,
            parseAttachmentsFromText(String(payload.content ?? "")),
          );
          updateAssistant((m) => ({
            ...m,
            toolsUsed: Array.from(new Set([...(m.toolsUsed ?? []), toolName])),
            attachments: mergeAttachments(m.attachments, atts),
          }));
          break;
        }

        case "ask-permission":
          setPendingPermission({
            id: String(payload.id ?? ""),
            tool: String(payload.tool ?? ""),
            arguments: (payload.arguments as Record<string, unknown>) ?? {},
            policy: payload.policy as string | undefined,
          });
          setStatusText("Waiting for your approval…");
          break;

        case "permission_denied":
          setStatusText(null);
          break;

        case "final": {
          const response = String(payload.response ?? "");
          const atts = mergeAttachments(
            payload.attachments as MessageAttachment[] | undefined,
            parseAttachmentsFromText(response),
          );
          updateAssistant((m) => ({
            ...m,
            content: m.content || response,
            route: (payload.route as RouteId) ?? m.route,
            routeReason: (payload.route_reason as string) ?? m.routeReason,
            toolsUsed:
              (payload.tools_used as string[] | undefined) ?? m.toolsUsed,
            disclaimer: (payload.disclaimer as string | null) ?? m.disclaimer,
            attachments: mergeAttachments(m.attachments, atts),
          }));
          setProcessing(false);
          setStatusText(null);
          assistantIdRef.current = null;
          break;
        }

        case "cancelled":
          updateAssistant((m) => ({
            ...m,
            content: m.content || "_(stopped)_",
          }));
          setProcessing(false);
          setStatusText(null);
          assistantIdRef.current = null;
          setPendingPermission(null);
          break;

        case "stream_end":
          if (payload.cancelled) {
            setProcessing(false);
            setStatusText(null);
            assistantIdRef.current = null;
          }
          break;

        case "error":
          setProcessing(false);
          setStatusText(null);
          assistantIdRef.current = null;
          pushMessage({
            id: uid(),
            role: "system",
            content: String(payload.message ?? "Unknown error"),
            timestamp: Date.now() / 1000,
          });
          break;

        case "camera": {
          const action = String(payload.action ?? "");
          if (action === "photo" || action === "analysis") {
            const content = String(
              payload.content ?? (payload.path ? `Saved ${payload.path}` : ""),
            );
            pushMessage({
              id: uid(),
              role: "tool",
              toolName: action === "analysis" ? "analyze_frame" : "take_photo",
              content,
              attachments: mergeAttachments(
                payload.attachments as MessageAttachment[] | undefined,
                parseAttachmentsFromText(content),
              ),
              timestamp: Date.now() / 1000,
            });
          }
          break;
        }

        case "voice_state": {
          const enabled = Boolean(payload.enabled);
          setVoiceMode(enabled);
          voiceCallbackRef.current?.(enabled);
          break;
        }
      }
    },
    [ensureAssistant, hydrateSession, pushMessage, updateAssistant],
  );

  handleEventRef.current = handleEvent;

  // --------------------------------------------------------------------- //
  // Connection
  // --------------------------------------------------------------------- //
  const pollHealth = useCallback(async () => {
    try {
      const res = await kageFetch("health");
      setApiLive(res.ok);
      return res.ok;
    } catch {
      setApiLive(false);
      return false;
    }
  }, []);

  const connectWs = useCallback(() => {
    if (wsRef.current?.readyState === WebSocket.OPEN) return;
    const url = `${getKageWsUrl()}?session=${encodeURIComponent(sessionIdRef.current)}`;
    let ws: WebSocket;
    try {
      ws = new WebSocket(url);
    } catch {
      return;
    }
    wsRef.current = ws;

    ws.onopen = () => {
      setWsLive(true);
      if (!connectedOnceRef.current) {
        connectedOnceRef.current = true;
      }
    };

    ws.onclose = () => {
      setWsLive(false);
      wsRef.current = null;
      reconnectRef.current = setTimeout(connectWs, 4000);
    };

    ws.onerror = () => setWsLive(false);

    ws.onmessage = (event) => {
      try {
        const frame = JSON.parse(event.data);
        if (frame.type === "event") {
          handleEventRef.current(frame.event, frame.payload ?? {});
        } else if (frame.type === "res" && frame.ok === false && frame.error) {
          if (frame.payload?.busy || /busy/i.test(String(frame.error))) {
            setStatusText("KAGE is busy — press Stop to interrupt.");
          }
        }
      } catch {
        /* ignore malformed */
      }
    };
  }, []);

  const reconnectWithSession = useCallback(
    (sid: string) => {
      sessionIdRef.current = sid;
      persistSessionId(sid);
      setSessionId(sid);
      lastHydratedRef.current = null; // force hydrate for new session
      assistantIdRef.current = null;
      setPendingPermission(null);
      setProcessing(false);
      setStatusText(null);
      setMessages([]);
      if (reconnectRef.current) clearTimeout(reconnectRef.current);
      try {
        wsRef.current?.close();
      } catch {
        /* ignore */
      }
      wsRef.current = null;
      void hydrateSession(sid).then(() => {
        lastHydratedRef.current = sid;
      });
      connectWs();
    },
    [connectWs, hydrateSession],
  );

  useEffect(() => {
    // Ensure session id is stored on first client mount.
    persistSessionId(sessionIdRef.current);
    setSessionId(sessionIdRef.current);
    pollHealth();
    connectWs();
    const healthTimer = setInterval(pollHealth, 4000);
    const onVisible = () => {
      if (document.visibilityState === "visible") {
        pollHealth();
        if (wsRef.current?.readyState !== WebSocket.OPEN) connectWs();
      }
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      if (reconnectRef.current) clearTimeout(reconnectRef.current);
      clearInterval(healthTimer);
      document.removeEventListener("visibilitychange", onVisible);
      wsRef.current?.close();
    };
  }, [pollHealth, connectWs]);

  // --------------------------------------------------------------------- //
  // Sending
  // --------------------------------------------------------------------- //
  const sendReq = useCallback(
    (method: string, params: Record<string, unknown> = {}) => {
      if (wsRef.current?.readyState !== WebSocket.OPEN) return false;
      wsRef.current.send(
        JSON.stringify({ type: "req", id: uid(), method, params }),
      );
      return true;
    },
    [],
  );

  const sendChat = useCallback(
    async (message: string) => {
      const trimmed = message.trim();
      if (!trimmed) return false;

      pushMessage({
        id: uid(),
        role: "user",
        content: trimmed,
        timestamp: Date.now() / 1000,
      });
      setProcessing(true);
      setStatusText("Thinking…");

      if (wsRef.current?.readyState === WebSocket.OPEN) {
        assistantIdRef.current = null;
        sendReq("chat", { message: trimmed, session_id: sessionIdRef.current });
        return true;
      }

      try {
        const res = await kageFetch("chat/turn", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            message: trimmed,
            session_id: sessionIdRef.current,
          }),
        });
        const data = await res.json();
        if (!res.ok || data.ok === false) {
          pushMessage({
            id: uid(),
            role: "system",
            content: data.error ?? "Chat request failed.",
            timestamp: Date.now() / 1000,
          });
        } else {
          const content = String(data.response ?? "").trim();
          pushMessage({
            id: uid(),
            role: "assistant",
            content: content || "No response returned.",
            route: data.route,
            routeReason: data.route_reason,
            toolsUsed: data.tools_used,
            disclaimer: data.disclaimer,
            attachments: mergeAttachments(
              data.attachments,
              parseAttachmentsFromText(content),
            ),
            timestamp: Date.now() / 1000,
          });
        }
        setApiLive(true);
      } catch {
        setApiLive(false);
        pushMessage({
          id: uid(),
          role: "system",
          content:
            "Cannot reach KAGE API. On phone use http://YOUR_PC_IP:3000/app (same Wi‑Fi).",
          timestamp: Date.now() / 1000,
        });
      } finally {
        setProcessing(false);
        setStatusText(null);
      }
      return true;
    },
    [pushMessage, sendReq],
  );

  const stop = useCallback(() => {
    setStatusText("Stopping…");
    if (!sendReq("stop")) {
      kageFetch("chat/stop", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: sessionIdRef.current }),
      }).catch(() => {});
    }
  }, [sendReq]);

  const respondPermission = useCallback(
    (id: string, allow: boolean) => {
      sendReq("permission_response", { id, allow });
      setPendingPermission(null);
      setStatusText(allow ? "Approved — continuing…" : "Denied.");
    },
    [sendReq],
  );

  const sendTool = useCallback(
    async (tool: string, params: Record<string, unknown> = {}) => {
      setProcessing(true);
      setStatusText(`Executing tool: ${tool}`);
      try {
        const res = await kageFetch("tools/run", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ tool, params }),
        });
        const data = await res.json();
        const content = data.ok
          ? String(data.result ?? "Done.")
          : String(data.error ?? "Tool failed");
        pushMessage({
          id: uid(),
          role: "tool",
          content,
          toolName: tool,
          attachments: mergeAttachments(
            data.attachments as MessageAttachment[] | undefined,
            parseAttachmentsFromText(content),
          ),
          timestamp: Date.now() / 1000,
        });
        setApiLive(true);
      } catch {
        setApiLive(false);
        pushMessage({
          id: uid(),
          role: "system",
          content: "Tool failed — KAGE API unreachable.",
          timestamp: Date.now() / 1000,
        });
      } finally {
        setProcessing(false);
        setStatusText(null);
      }
      return true;
    },
    [pushMessage],
  );

  const clearHistory = useCallback(async () => {
    const sid = sessionIdRef.current;
    try {
      await kageFetch(`memory/sessions/${encodeURIComponent(sid)}/messages`, {
        method: "DELETE",
      });
    } catch {
      /* ignore */
    }
    setMessages([]);
    assistantIdRef.current = null;
    setPendingPermission(null);
    sendReq("clear_history");
  }, [sendReq]);

  const deleteMessage = useCallback((id: string) => {
    setMessages((prev) => prev.filter((m) => m.id !== id));
  }, []);

  const clearAuditEntries = useCallback(async () => {
    const sid = sessionIdRef.current;
    try {
      await kageFetch(`memory/sessions/${encodeURIComponent(sid)}/messages`, {
        method: "DELETE",
      });
    } catch {
      /* ignore */
    }
    setMessages([]);
  }, []);

  const switchSession = useCallback(
    (id: string) => {
      if (!id || id === sessionIdRef.current) return;
      reconnectWithSession(id);
    },
    [reconnectWithSession],
  );

  const newSession = useCallback(async () => {
    // Local blank chat only — nothing is written to DB until the first message.
    const sid = `sess-${uid()}`;
    reconnectWithSession(sid);
    return sid;
  }, [reconnectWithSession]);

  const deleteSession = useCallback(
    async (id: string) => {
      if (!id) return;
      try {
        await kageFetch(`memory/sessions/${encodeURIComponent(id)}`, {
          method: "DELETE",
        });
      } catch {
        /* ignore */
      }
      if (id === sessionIdRef.current) {
        await newSession();
      }
    },
    [newSession],
  );

  const setVoiceModeCallback = useCallback(
    (cb: ((enabled: boolean) => void) | null) => {
      voiceCallbackRef.current = cb;
    },
    [],
  );

  const sendVoiceToggle = useCallback(
    () => sendReq("voice", { action: "toggle" }),
    [sendReq],
  );

  const sendVoiceSet = useCallback(
    (enabled: boolean) => sendReq("voice", { action: "set", enabled }),
    [sendReq],
  );

  return {
    connected,
    wsLive,
    apiLive,
    messages,
    processing,
    statusText,
    voiceMode,
    pendingPermission,
    sessionId,
    sendChat,
    sendTool,
    stop,
    respondPermission,
    clearHistory,
    deleteMessage,
    clearAuditEntries,
    switchSession,
    newSession,
    deleteSession,
    sendVoiceToggle,
    sendVoiceSet,
    setVoiceModeCallback,
  };
}
