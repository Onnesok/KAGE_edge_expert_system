import { check2, grid, loading1 } from "@/lib/brainwave/assets";
import { roadmap } from "@/constants/brainwave";
import Button from "@/components/brainwave/Button";
import Heading from "@/components/brainwave/Heading";
import Section from "@/components/brainwave/Section";
import Tagline from "@/components/brainwave/Tagline";

const Roadmap = () => (
  <Section className="overflow-hidden" id="impact">
    <div className="container md:pb-10">
      <Heading tag="Prototypes for Humanity" title="What we're building" />

      <div className="relative grid gap-6 md:grid-cols-2 md:gap-4 md:pb-[7rem]">
        {roadmap.map((item) => {
          const status = item.status === "done" ? "Done" : "In progress";

          return (
            <div
              className="rounded-[2.5rem] border-default p-0.25 md:flex even:md:translate-y-[7rem]"
              key={item.id}
            >
              <div className="relative overflow-hidden rounded-[2.4375rem] surface p-8 shadow-[0_8px_30px_rgba(15,23,42,0.06)] dark:shadow-none xl:p-15">
                <div className="absolute left-0 top-0 max-w-full opacity-[0.35]">
                  <img
                    className="pointer-events-none w-full select-none"
                    src={grid}
                    width={550}
                    height={550}
                    alt=""
                  />
                </div>
                <div className="relative z-1">
                  <div className="mb-8 flex max-w-[27rem] items-center justify-between md:mb-20">
                    <Tagline>{item.date}</Tagline>

                    <div className="flex items-center rounded surface-raised px-4 py-1 text-primary shadow-[0_0_0_1px_#E2E0EA] dark:shadow-[0_0_0_1px_#252134]">
                      <img
                        className={`mr-2.5 ${
                          item.status !== "done" && "animate-spin"
                        } pointer-events-none select-none`}
                        src={item.status === "done" ? check2 : loading1}
                        width={16}
                        height={16}
                        alt={status}
                      />
                      <div className="tagline !text-secondary">{status}</div>
                    </div>
                  </div>

                  <div className="mb-10 -mx-15 -my-10">
                    <img
                      className={`w-full ${
                        item.status !== "done" && "animate-pulse"
                      } pointer-events-none select-none`}
                      src={item.imageUrl}
                      width={628}
                      height={426}
                      alt={item.title}
                    />
                  </div>
                  <h4 className="h4 mb-4 text-primary">{item.title}</h4>
                  <p className="body-2 text-muted">{item.text}</p>
                </div>
              </div>
            </div>
          );
        })}
      </div>

      <div className="mt-12 flex justify-center md:mt-15 xl:mt-20">
        <Button href="/app" light>
          Get started
        </Button>
      </div>
    </div>
  </Section>
);

export default Roadmap;
