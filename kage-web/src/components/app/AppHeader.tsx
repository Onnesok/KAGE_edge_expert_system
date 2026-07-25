"use client";

import Link from "next/link";
import type { RouteId } from "@/lib/types/kage";
import { KAGE_TAGLINE } from "@/constants/brainwave";
import ThemeToggle from "@/components/ThemeToggle";
import RouteBadge from "./RouteBadge";

interface AppHeaderProps {
  connected: boolean;
  elsaConnected?: boolean;
  activeRoute?: RouteId;
  onToggleTools?: () => void;
  toolsOpen?: boolean;
}

function MenuIcon() {
  return (
    <svg width="18" height="14" viewBox="0 0 18 14" fill="none" aria-hidden>
      <rect x="0" y="0" width="18" height="2" rx="1" fill="currentColor" />
      <rect x="0" y="6" width="18" height="2" rx="1" fill="currentColor" />
      <rect x="0" y="12" width="18" height="2" rx="1" fill="currentColor" />
    </svg>
  );
}

function StatusPill({
  label,
  live,
}: {
  label: string;
  live: boolean;
}) {
  return (
    <span
      className={`tagline hidden items-center gap-1.5 rounded-full border px-3 py-1.5 sm:flex ${
        live
          ? "border-emerald-200 bg-emerald-50 text-emerald-800 dark:border-emerald-800/50 dark:bg-emerald-950/40 dark:text-emerald-300"
          : "border-default surface-raised text-muted"
      }`}
    >
      <span
        className={`h-1.5 w-1.5 rounded-full ${
          live ? "animate-pulse bg-emerald-500" : "bg-[var(--kage-text-muted)]"
        }`}
      />
      {label}
    </span>
  );
}

export default function AppHeader({
  connected,
  elsaConnected,
  activeRoute,
  onToggleTools,
  toolsOpen,
}: AppHeaderProps) {
  return (
    <header className="relative z-[100] shrink-0 border-b border-default surface">
      <div className="flex items-center justify-between gap-3 px-3 py-3 md:px-5">
        <div className="flex min-w-0 items-center gap-2 md:gap-3">
          {onToggleTools && (
            <button
              type="button"
              onClick={onToggleTools}
              aria-label="Toggle tools"
              className={`flex h-11 w-11 shrink-0 touch-manipulation items-center justify-center rounded-lg border text-sm transition md:hidden ${
                toolsOpen
                  ? "kage-tab-active border-transparent"
                  : "border-default text-muted hover:surface-muted hover:text-primary"
              }`}
            >
              <MenuIcon />
            </button>
          )}
          <Link href="/" className="group flex min-w-0 items-center gap-2 md:gap-3">
            <span className="font-code text-sm font-bold uppercase tracking-[0.18em] text-primary transition-colors group-hover:text-[var(--kage-accent)] md:text-base">
              KAGE
            </span>
            <span className="hidden h-4 w-px bg-[var(--kage-border)] sm:block" />
            <span className="hidden min-w-0 flex-col sm:flex">
              <span className="font-code text-[10px] font-bold uppercase tracking-wider text-primary">
                Caregiver Console
              </span>
              <span className="tagline truncate text-[10px] text-muted">
                {KAGE_TAGLINE}
              </span>
            </span>
          </Link>
          {activeRoute && (
            <RouteBadge route={activeRoute} />
          )}
        </div>

        <div className="flex shrink-0 items-center gap-2">
          <StatusPill label="ELSA" live={!!elsaConnected} />
          <StatusPill label={connected ? "Live" : "Offline"} live={connected} />
          <ThemeToggle />
        </div>
      </div>
    </header>
  );
}
