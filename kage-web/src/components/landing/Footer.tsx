import { KAGE_NAME, KAGE_TAGLINE } from "@/lib/constants/kage-content";

export default function Footer() {
  return (
    <footer className="border-t border-border py-10">
      <div className="container flex flex-col items-center justify-between gap-4 md:flex-row">
        <div>
          <p className="font-semibold">{KAGE_NAME}</p>
          <p className="text-sm text-muted">{KAGE_TAGLINE}</p>
        </div>
        <p className="text-sm text-muted">
          Prototypes for Humanity 2026 · Edge-first eldercare research prototype
        </p>
      </div>
    </footer>
  );
}
