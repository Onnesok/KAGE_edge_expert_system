import Benefits from "@/components/brainwave/Benefits";
import Collaboration from "@/components/brainwave/Collaboration";
import Footer from "@/components/brainwave/Footer";
import Header from "@/components/brainwave/Header";
import Hero from "@/components/brainwave/Hero";
import Pricing from "@/components/brainwave/Pricing";
import Roadmap from "@/components/brainwave/Roadmap";
import Services from "@/components/brainwave/Services";
import ButtonGradient from "@/components/brainwave/assets/svg/ButtonGradient";

export default function HomePage() {
  return (
    <div className="overflow-x-hidden bg-white pt-[4.75rem] dark:bg-n-8">
      <Header />
      <Hero />
      <Benefits />
      <Collaboration />
      <Services />
      <Pricing />
      <Roadmap />
      <Footer />
      <ButtonGradient />
    </div>
  );
}
