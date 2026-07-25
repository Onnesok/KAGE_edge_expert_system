"use client";

import { useCallback, useEffect, useRef, useState } from "react";

type SpeechRecognitionCtor = new () => SpeechRecognition;

function getSpeechRecognition(): SpeechRecognitionCtor | null {
  if (typeof window === "undefined") return null;
  return (
    window.SpeechRecognition ??
    (window as Window & { webkitSpeechRecognition?: SpeechRecognitionCtor })
      .webkitSpeechRecognition ??
    null
  );
}

export function useVoiceChat(onTranscript: (text: string) => void) {
  const [voiceMode, setVoiceMode] = useState(false);
  const [listening, setListening] = useState(false);
  const [supported, setSupported] = useState(false);
  const recognitionRef = useRef<SpeechRecognition | null>(null);
  const voiceModeRef = useRef(false);
  const onTranscriptRef = useRef(onTranscript);

  useEffect(() => {
    onTranscriptRef.current = onTranscript;
  }, [onTranscript]);

  useEffect(() => {
    setSupported(Boolean(getSpeechRecognition()));
  }, []);

  useEffect(() => {
    voiceModeRef.current = voiceMode;
  }, [voiceMode]);

  const stopListening = useCallback(() => {
    try {
      recognitionRef.current?.stop();
    } catch {
      /* ignore */
    }
    setListening(false);
  }, []);

  const startListening = useCallback(() => {
    const SR = getSpeechRecognition();
    if (!SR || !voiceModeRef.current) return;

    try {
      recognitionRef.current?.stop();
    } catch {
      /* ignore */
    }

    const rec = new SR();
    rec.continuous = false;
    rec.interimResults = false;
    rec.lang = "en-US";
    rec.maxAlternatives = 1;

    rec.onstart = () => setListening(true);
    rec.onend = () => setListening(false);
    rec.onerror = () => setListening(false);
    rec.onresult = (event: SpeechRecognitionEvent) => {
      let final = "";
      for (let i = event.resultIndex; i < event.results.length; i++) {
        if (event.results[i].isFinal) {
          final += event.results[i][0]?.transcript ?? "";
        }
      }
      const trimmed = final.trim();
      if (trimmed) {
        onTranscriptRef.current(trimmed);
      }
    };

    recognitionRef.current = rec;
    try {
      rec.start();
    } catch {
      setListening(false);
    }
  }, []);

  const speak = useCallback((text: string, opts?: { force?: boolean }) => {
    if (typeof window === "undefined" || !text.trim()) return;
    if (!voiceModeRef.current && !opts?.force) return;
    const cleaned = text.replace(/\[TOOL:[^\]]+\]/g, "").trim();
    if (!cleaned) return;
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(cleaned.slice(0, 4000));
    utterance.rate = 1;
    utterance.pitch = 1;
    window.speechSynthesis.speak(utterance);
  }, []);

  const stopSpeaking = useCallback(() => {
    if (typeof window === "undefined") return;
    window.speechSynthesis.cancel();
  }, []);

  const setVoiceModeEnabled = useCallback(
    (enabled: boolean) => {
      setVoiceMode(enabled);
      voiceModeRef.current = enabled;
      if (!enabled) {
        stopListening();
        window.speechSynthesis?.cancel();
        return;
      }
      window.setTimeout(() => startListening(), 200);
    },
    [startListening, stopListening],
  );

  const toggleVoiceMode = useCallback(() => {
    setVoiceModeEnabled(!voiceModeRef.current);
  }, [setVoiceModeEnabled]);

  useEffect(() => {
    return () => {
      stopListening();
      window.speechSynthesis?.cancel();
    };
  }, [stopListening]);

  return {
    voiceMode,
    listening,
    supported,
    toggleVoiceMode,
    setVoiceModeEnabled,
    startListening,
    stopListening,
    speak,
    stopSpeaking,
  };
}
