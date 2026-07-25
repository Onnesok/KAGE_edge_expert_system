"use client";

import { useEffect, useState } from "react";
import {
  getKageApiDirectUrl,
  getKageApiUrl,
  getKageVideoFeedUrl,
  getKageWsUrl,
} from "@/lib/config";

export function useKageEndpoints() {
  const [apiUrl, setApiUrl] = useState(getKageApiUrl);
  const [apiDirectUrl, setApiDirectUrl] = useState(getKageApiDirectUrl);
  const [videoUrl, setVideoUrl] = useState(getKageVideoFeedUrl);
  const [wsUrl, setWsUrl] = useState(getKageWsUrl);

  useEffect(() => {
    setApiUrl(getKageApiUrl());
    setApiDirectUrl(getKageApiDirectUrl());
    setVideoUrl(getKageVideoFeedUrl());
    setWsUrl(getKageWsUrl());
  }, []);

  return { apiUrl, apiDirectUrl, videoUrl, wsUrl };
}
