import { brainwaveSymbol, check, curve } from "@/lib/brainwave/assets";
import { collabApps, collabContent, collabText } from "@/constants/brainwave";
import Button from "@/components/brainwave/Button";
import { LeftCurve, RightCurve } from "@/components/brainwave/design/Collaboration";
import Section from "@/components/brainwave/Section";

const Collaboration = () => {
  return (
    <Section crosses id="architecture">
      <div className="container flex flex-col gap-10 lg:flex-row lg:gap-16">
        <div className="max-w-[25rem] shrink-0">
          <h2 className="h2 mb-4 text-primary md:mb-8">
            Four-tier edge architecture for{" "}
            <span className="relative inline-block font-semibold">
              eldercare
              <img
                src={curve}
                className="absolute top-full left-0 w-full xl:-mt-2 pointer-events-none select-none"
                width={624}
                height={28}
                alt=""
              />
            </span>
          </h2>

          <ul className="mb-8 max-w-[22rem] md:mb-12">
            {collabContent.map((item) => (
              <li className="mb-3 py-2" key={item.id}>
                <div className="flex items-center">
                  <img src={check} width={24} alt="" height={24} />
                  <h6 className="body-2 ml-4 font-semibold text-primary">
                    {item.title}
                  </h6>
                </div>
                {item.text && (
                  <p className="body-2 mt-2 text-n-4">{item.text}</p>
                )}
              </li>
            ))}
          </ul>

          <Button href="/app" light>
            Get started
          </Button>
        </div>

        <div className="mx-auto w-full max-w-md lg:ml-auto lg:max-w-none xl:w-[38rem]">
          <p className="body-2 mb-8 text-center text-n-4 lg:mb-12 lg:text-left">
            {collabText}
          </p>

          <div className="relative mx-auto flex aspect-square w-full max-w-[18rem] scale-90 items-center justify-center rounded-full border border-stroke-1 bg-gradient-to-b from-slate-50 to-white dark:border-n-6 dark:from-n-8 dark:to-n-7 sm:max-w-[22rem] sm:scale-100">
            <div className="flex aspect-square w-[65%] items-center justify-center rounded-full border border-stroke-1 dark:border-n-6">
              <div className="m-auto aspect-square w-[4.5rem] rounded-full border border-stroke-1 bg-white p-1 shadow-sm dark:border-n-6 dark:bg-n-8 dark:shadow-none">
                <div className="flex h-full w-full items-center justify-center rounded-full bg-slate-50 dark:bg-n-7">
                  <img src={brainwaveSymbol} width={40} height={40} alt="KAGE" />
                </div>
              </div>
            </div>

            <ul>
              {collabApps.map((app, i) => (
                <li
                  key={app.id}
                  className={`absolute top-0 left-1/2 h-1/2 origin-bottom -ml-[1.4rem] rotate-${i * 45}`}
                >
                  <div
                    className={`relative -top-[1.4rem] flex h-10 w-10 items-center justify-center rounded-xl border border-stroke-1 bg-white shadow-sm dark:border-n-6 dark:bg-n-8 dark:shadow-none sm:h-12 sm:w-12 -rotate-${i * 45}`}
                  >
                    <img
                      src={app.icon}
                      alt={app.title}
                      width={app.width}
                      height={app.height}
                      className="max-h-[60%] max-w-[60%]"
                    />
                  </div>
                </li>
              ))}
            </ul>

            <LeftCurve />
            <RightCurve />
          </div>
        </div>
      </div>
    </Section>
  );
};

export default Collaboration;
