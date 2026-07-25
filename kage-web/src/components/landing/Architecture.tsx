export default function Architecture() {
  const tiers = [
    {
      tier: "Tier 1",
      title: "ELSA / Mochi sensing",
      text: "ESP32 environmental node — temperature, humidity, PM, CO₂, TVOC.",
    },
    {
      tier: "Tier 2",
      title: "Edge context",
      text: "SQLite memory, sensor polling, WiFi management, audit traces.",
    },
    {
      tier: "Tier 3",
      title: "Agent orchestration",
      text: "LangGraph workflows, 6-route classifier, 20+ governed tools.",
    },
    {
      tier: "Tier 4",
      title: "Caregiver web console",
      text: "This Next.js app — chat, sensors, camera, tools, audit log.",
    },
  ];

  return (
    <section id="architecture" className="bg-surface py-20 md:py-28">
      <div className="container">
        <div className="mx-auto mb-14 max-w-2xl text-center">
          <p className="tagline mb-3">Architecture</p>
          <h2 className="h2 mb-4">Four-tier edge stack</h2>
          <p className="body-lg">
            From embodied hardware to caregiver dashboard — privacy-preserving
            agentic AI designed for home-based eldercare.
          </p>
        </div>
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
          {tiers.map((item) => (
            <div
              key={item.tier}
              className="rounded-2xl border border-border bg-white p-5 shadow-sm"
            >
              <p className="tagline mb-2">{item.tier}</p>
              <h3 className="mb-2 font-semibold">{item.title}</h3>
              <p className="text-sm text-muted">{item.text}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
