import Arrow from "@/components/brainwave/assets/svg/Arrow";
import ClipPath from "@/components/brainwave/assets/svg/ClipPath";
import { benefits } from "@/constants/brainwave";
import Heading from "@/components/brainwave/Heading";
import Section from "@/components/brainwave/Section";
import { curve } from "@/lib/brainwave/assets";

const Benefits = () => {
  return (
    <Section id="features">
      <div className="container relative z-2">
        <Heading
          className="md:max-w-md lg:max-w-2xl"
          title={
            <>
              Edge-first eldercare with{" "}
              <span className="relative inline-block font-semibold">
                KAGE
                <img
                  src={curve}
                  className="pointer-events-none absolute top-full left-0 w-full select-none xl:-mt-2"
                  width={624}
                  height={28}
                  alt=""
                />
              </span>
            </>
          }
        />

        <div className="mb-10 flex flex-wrap gap-10">
          {benefits.map((benefit) => (
            <div
              className="relative block bg-[length:100%_100%] bg-no-repeat p-0.5 md:max-w-[24rem]"
              style={{
                backgroundImage: `url(${benefit.backgroundUrl})`,
              }}
              key={benefit.id}
            >
              <div className="pointer-events-none relative z-2 flex min-h-[22rem] flex-col p-[2.4rem]">
                <h5 className="h5 mb-5 text-primary">{benefit.title}</h5>
                <p className="body-2 mb-6 text-muted">{benefit.text}</p>
                <div className="mt-auto flex items-center">
                  <img
                    src={benefit.iconUrl}
                    width={48}
                    height={48}
                    alt={benefit.title}
                  />

                  <p className="ml-auto font-code text-xs font-bold uppercase tracking-wider text-primary">
                    Explore more
                  </p>
                  <Arrow className="fill-n-8 dark:fill-n-1" />
                </div>
              </div>

              <div
                className="absolute inset-0.5 bg-white dark:bg-n-8"
                style={{ clipPath: "url(#benefits)" }}
              >
                <div className="absolute inset-0 opacity-0 transition-opacity hover:opacity-[0.06]">
                  {benefit.imageUrl && (
                    <img
                      src={benefit.imageUrl}
                      width={380}
                      height={362}
                      alt={benefit.title}
                      className="h-full w-full object-cover"
                    />
                  )}
                </div>
              </div>

              <ClipPath />
            </div>
          ))}
        </div>
      </div>
    </Section>
  );
};

export default Benefits;
