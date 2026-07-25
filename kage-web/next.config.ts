import type { NextConfig } from "next";
import os from "os";

const apiBase = process.env.KAGE_BACKEND_URL ?? "http://127.0.0.1:8000";

function lanDevOrigins(): string[] {
  const origins = new Set<string>(["localhost", "127.0.0.1"]);
  for (const nets of Object.values(os.networkInterfaces())) {
    for (const net of nets ?? []) {
      if (net?.family === "IPv4" && !net.internal && net.address) {
        origins.add(net.address);
      }
    }
  }
  return [...origins];
}

const nextConfig: NextConfig = {
  // Required for Next.js 16 when opening dev server from phone/tablet on LAN
  allowedDevOrigins: lanDevOrigins(),
  async rewrites() {
    return [
      {
        source: "/kage-api/video_feed",
        destination: `${apiBase}/video_feed`,
      },
      {
        // Typed WebSocket gateway (single-process backend on :8000/ws).
        source: "/kage-api/ws",
        destination: `${apiBase}/ws`,
      },
      {
        source: "/kage-api/:path*",
        destination: `${apiBase}/api/:path*`,
      },
    ];
  },
};

export default nextConfig;
