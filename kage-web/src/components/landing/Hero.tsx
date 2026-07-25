"use client";

import Link from "next/link";
import { motion } from "framer-motion";
import { useEffect, useState } from "react";
import { heroRotating, KAGE_TAGLINE } from "@/lib/constants/kage-content";

export default function Hero() {
  const [index, setIndex] = useState(0);

  useEffect(() => {
    const timer = setInterval(() => {
      setIndex((i) => (i + 1) % heroRotating.length);
    }, 2800);
    return () => clearInterval(timer);
  }, []);

  return (
    <section className="hero-glow relative overflow-hidden pt-32 pb-20 md:pt-40 md:pb-28">
      <div className="container relative z-10">
        <div className="mx-auto max-w-4xl text-center">
          <p className="tagline mb-4">Prototypes for Humanity · Eldercare AI</p>
          <h1 className="h1 mb-6">
            Governed agentic care for{" "}
            <span className="gradient-text">{heroRotating[index]}</span>
          </h1>
          <p className="body-lg mx-auto mb-8 max-w-2xl">
            {KAGE_TAGLINE} — an edge-first platform that routes every caregiver
            conversation through governed tools, live ELSA sensors, and
            transparent audit trails.
          </p>
          <div className="flex flex-col items-center justify-center gap-3 sm:flex-row">
            <Link
              href="/app"
              className="rounded-full bg-accent px-8 py-3 text-sm font-semibold text-white shadow-lg shadow-indigo-200 transition hover:bg-indigo-600"
            >
              Open Caregiver Console
            </Link>
            <a
              href="#architecture"
              className="rounded-full border border-border bg-white px-8 py-3 text-sm font-semibold text-foreground transition hover:bg-surface"
            >
              See architecture
            </a>
          </div>
        </div>

        <motion.div
          initial={{ opacity: 0, y: 24 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.6, delay: 0.2 }}
          className="mx-auto mt-16 max-w-5xl"
        >
          <div className="glass-card overflow-hidden rounded-2xl p-1">
            <div className="rounded-xl bg-surface p-4 md:p-6">
              <div className="mb-4 flex items-center gap-2 border-b border-border pb-4">
                <span className="h-3 w-3 rounded-full bg-rose-400" />
                <span className="h-3 w-3 rounded-full bg-amber-400" />
                <span className="h-3 w-3 rounded-full bg-emerald-400" />
                <span className="ml-3 text-xs text-muted">KAGE Console Preview</span>
              </div>
              <div className="grid gap-4 md:grid-cols-5">
                <div className="md:col-span-3 space-y-3 rounded-xl border border-border bg-white p-4">
                  <div className="rounded-lg bg-accent-soft px-3 py-2 text-sm text-indigo-900">
                    What is the room temperature and air quality right now?
                  </div>
                  <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-900">
                    <span className="mr-2 rounded-full bg-emerald-200 px-2 py-0.5 text-xs font-medium">
                      environmental
                    </span>
                    Live ELSA reading: 28.4°C, 62% RH, CO₂ 812 ppm, PM2.5 18 µg/m³.
                  </div>
                </div>
                <div className="md:col-span-2 space-y-3">
                  <div className="rounded-xl border border-border bg-white p-3">
                    <p className="text-xs font-medium text-muted">ELSA Sensors</p>
                    <p className="mt-1 text-lg font-semibold">28.4°C · Good air</p>
                  </div>
                  <div className="rounded-xl border border-border bg-white p-3">
                    <p className="text-xs font-medium text-muted">Active route</p>
                    <p className="mt-1 text-sm font-medium text-emerald-700">
                      environmental → elsa_json_telemetry
                    </p>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </motion.div>
      </div>
    </section>
  );
}
