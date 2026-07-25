"use client";

import { type ReactNode } from "react";
import ButtonSvg from "@/components/brainwave/assets/svg/ButtonSvg";

interface ConsoleActionButtonProps {
  children: ReactNode;
  disabled?: boolean;
  type?: "button" | "submit";
  onClick?: () => void;
  className?: string;
}

export default function ConsoleActionButton({
  children,
  disabled,
  type = "button",
  onClick,
  className = "",
}: ConsoleActionButtonProps) {
  return (
    <button
      type={type}
      disabled={disabled}
      onClick={onClick}
      className={`button relative inline-flex h-11 shrink-0 items-center justify-center px-7 font-code text-xs font-bold uppercase tracking-wider text-n-8 transition-colors hover:text-color-1 disabled:cursor-not-allowed disabled:opacity-50 ${className}`}
    >
      <span className="relative z-10">{children}</span>
      {ButtonSvg(false, "default")}
    </button>
  );
}
