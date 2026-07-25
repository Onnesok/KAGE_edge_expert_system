import { smallSphere, stars } from "@/lib/brainwave/assets";
import { LeftLine, RightLine } from "@/components/brainwave/design/Pricing";
import Heading from "@/components/brainwave/Heading";
import PricingList from "./PricingList";
import Section from "@/components/brainwave/Section";

const Pricing = () => {
  return (
    <Section className="overflow-hidden" id="routes">
      <div className="container relative z-2">
        <div className="hidden relative justify-center mb-[6.5rem] lg:flex">
          <img
            src={smallSphere}
            className="relative z-1 pointer-events-none select-none"
            width={255}
            height={255}
            alt="Sphere"
          />

          <div className="absolute top-1/2 left-1/2 w-[60rem] -translate-x-1/2 -translate-y-1/2 pointer-events-none">
            <img
              src={stars}
              className="w-full animate-pulse pointer-events-none select-none"
              width={950}
              height={400}
              alt="Stars"
            />
          </div>
        </div>

        <Heading
          tag="Six governed routes"
          title="Adaptive route selection"
        />

        <div className="relative">
          <PricingList />
          <LeftLine />
          <RightLine />
        </div>

        <div className="flex justify-center mt-10">
          <a
            className="text-xs font-code font-bold tracking-wider uppercase border-b text-primary border-n-8 dark:border-n-1"
            href="#"
          >
            See the full details
          </a>
        </div>
      </div>
    </Section>
  );
};

export default Pricing;
