import { benefits } from "@/lib/constants/kage-content";

export default function Benefits() {
  return (
    <section id="features" className="py-20 md:py-28">
      <div className="container">
        <div className="mx-auto mb-14 max-w-2xl text-center">
          <p className="tagline mb-3">Features</p>
          <h2 className="h2 mb-4">Edge-first eldercare, governed by design</h2>
          <p className="body-lg">
            KAGE combines ambient sensing, multimodal AI, and caregiver
            transparency — built for aging-in-place with academic rigour.
          </p>
        </div>
        <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
          {benefits.map((item) => (
            <article
              key={item.title}
              className="glass-card rounded-2xl p-6 transition hover:-translate-y-1 hover:shadow-lg"
            >
              <div className="mb-4 text-3xl">{item.icon}</div>
              <h3 className="mb-2 text-lg font-semibold">{item.title}</h3>
              <p className="text-sm leading-relaxed text-muted">{item.text}</p>
            </article>
          ))}
        </div>
      </div>
    </section>
  );
}
