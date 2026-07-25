import { routes } from "@/lib/constants/kage-content";

export default function RoutesSection() {
  return (
    <section id="routes" className="bg-surface py-20 md:py-28">
      <div className="container">
        <div className="mx-auto mb-14 max-w-2xl text-center">
          <p className="tagline mb-3">Agentic routing</p>
          <h2 className="h2 mb-4">Six governed routes</h2>
          <p className="body-lg">
            Every user turn is classified and routed to the right model and
            tools — with full audit visibility in the caregiver console.
          </p>
        </div>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {routes.map((route) => (
            <div
              key={route.id}
              className={`rounded-2xl border p-5 ${route.color}`}
            >
              <h3 className="mb-2 font-semibold">{route.label}</h3>
              <p className="text-sm leading-relaxed opacity-90">
                {route.description}
              </p>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
