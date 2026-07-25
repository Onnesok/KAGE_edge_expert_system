import Link from "next/link";
import { KAGE_NAME, KAGE_TAGLINE } from "@/lib/constants/kage-content";

export default function CTA() {
  return (
    <section className="py-20">
      <div className="container">
        <div className="relative overflow-hidden rounded-3xl bg-gradient-to-br from-indigo-600 via-violet-600 to-sky-500 px-8 py-14 text-center text-white md:px-16">
          <div className="relative z-10 mx-auto max-w-2xl">
            <h2 className="h2 mb-4 text-white">
              Ready to explore {KAGE_NAME}?
            </h2>
            <p className="mb-8 text-lg text-indigo-100">{KAGE_TAGLINE}</p>
            <Link
              href="/app"
              className="inline-block rounded-full bg-white px-8 py-3 text-sm font-semibold text-indigo-700 transition hover:bg-indigo-50"
            >
              Launch Caregiver Console
            </Link>
          </div>
        </div>
      </div>
    </section>
  );
}
