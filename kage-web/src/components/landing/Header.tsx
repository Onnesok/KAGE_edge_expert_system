"use client";

import Link from "next/link";
import { useState } from "react";
import { KAGE_NAME, navigation } from "@/lib/constants/kage-content";

export default function Header() {
  const [open, setOpen] = useState(false);

  return (
    <header className="fixed inset-x-0 top-0 z-50 border-b border-border bg-white/80 backdrop-blur-md">
      <div className="container flex h-16 items-center justify-between">
        <Link href="/" className="flex items-center gap-2 font-semibold">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-accent text-sm text-white">
            K
          </span>
          <span>{KAGE_NAME}</span>
        </Link>

        <nav className="hidden items-center gap-8 md:flex">
          {navigation.map((item) => (
            <a
              key={item.href}
              href={item.href}
              className="text-sm text-muted transition hover:text-foreground"
            >
              {item.label}
            </a>
          ))}
        </nav>

        <div className="hidden items-center gap-3 md:flex">
          <Link
            href="/app"
            className="rounded-full bg-accent px-5 py-2 text-sm font-medium text-white transition hover:bg-indigo-600"
          >
            Open Console
          </Link>
        </div>

        <button
          type="button"
          className="md:hidden rounded-lg border border-border px-3 py-1.5 text-sm"
          onClick={() => setOpen((v) => !v)}
          aria-label="Toggle menu"
        >
          Menu
        </button>
      </div>

      {open && (
        <div className="border-t border-border bg-white px-5 py-4 md:hidden">
          <div className="flex flex-col gap-3">
            {navigation.map((item) => (
              <a
                key={item.href}
                href={item.href}
                className="text-sm text-muted"
                onClick={() => setOpen(false)}
              >
                {item.label}
              </a>
            ))}
            <Link
              href="/app"
              className="rounded-full bg-accent px-5 py-2 text-center text-sm font-medium text-white"
            >
              Open Console
            </Link>
          </div>
        </div>
      )}
    </header>
  );
}
