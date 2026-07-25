import { stats } from "@/lib/constants/kage-content";

export default function Stats() {
  return (
    <section id="impact" className="py-20 md:py-28">
      <div className="container">
        <div className="mx-auto mb-14 max-w-2xl text-center">
          <p className="tagline mb-3">Impact</p>
          <h2 className="h2 mb-4">Research-backed prototype metrics</h2>
          <p className="body-lg">
            Built for Prototypes for Humanity — demonstrating real-world
            eldercare impact with measurable evaluation results.
          </p>
        </div>
        <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
          {stats.map((stat) => (
            <div
              key={stat.label}
              className="glass-card rounded-2xl p-6 text-center"
            >
              <p className="gradient-text text-3xl font-bold">{stat.value}</p>
              <p className="mt-2 text-sm text-muted">{stat.label}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
