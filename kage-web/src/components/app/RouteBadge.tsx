import type { RouteId } from "@/lib/types/kage";

const ROUTE_LABELS: Record<RouteId, string> = {
  environmental: "Environmental",
  guarded_health: "Guarded Health",
  visual_vlm: "Visual VLM",
  web_grounded: "Web Grounded",
  dashboard_control: "Dashboard",
  local_general: "Local General",
};

const ROUTE_COLORS: Record<RouteId, string> = {
  environmental:
    "border-emerald-200 bg-emerald-50 text-emerald-800 dark:border-emerald-800/50 dark:bg-emerald-950/40 dark:text-emerald-300",
  guarded_health:
    "border-rose-200 bg-rose-50 text-rose-800 dark:border-rose-800/50 dark:bg-rose-950/40 dark:text-rose-300",
  visual_vlm:
    "border-violet-200 bg-violet-50 text-violet-800 dark:border-violet-800/50 dark:bg-violet-950/40 dark:text-violet-300",
  web_grounded:
    "border-sky-200 bg-sky-50 text-sky-800 dark:border-sky-800/50 dark:bg-sky-950/40 dark:text-sky-300",
  dashboard_control:
    "border-amber-200 bg-amber-50 text-amber-800 dark:border-amber-800/50 dark:bg-amber-950/40 dark:text-amber-300",
  local_general:
    "border-stroke-1 bg-slate-50 text-n-5 dark:border-n-6 dark:bg-n-7 dark:text-n-3",
};

export default function RouteBadge({ route }: { route: RouteId }) {
  return (
    <span
      className={`inline-flex rounded-full border px-2.5 py-0.5 font-code text-[10px] font-bold uppercase tracking-wider ${ROUTE_COLORS[route]}`}
    >
      {ROUTE_LABELS[route]}
    </span>
  );
}
