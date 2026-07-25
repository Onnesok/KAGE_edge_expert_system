import { check } from "@/lib/brainwave/assets";
import { pricing } from "@/constants/brainwave";
import Button from "@/components/brainwave/Button";

const PricingList = () => {
  return (
    <div className="flex max-lg:flex-wrap items-stretch justify-center gap-[1rem]">
      {pricing.map((plan, i) => (
        <div
          key={plan.id}
          className="flex h-full w-[19rem] max-lg:w-full flex-col rounded-[2rem] border-default surface px-6 shadow-[0_8px_30px_rgba(15,23,42,0.06)] odd:my-4 odd:py-8 even:py-14 dark:shadow-none lg:w-auto [&>h4]:first:text-color-2 [&>h4]:even:text-color-1 [&>h4]:last:text-color-3"
        >
          <h4 className="h4 mb-4">{plan.title}</h4>
          <p className="body-2 mb-3 min-h-[4rem] text-n-4">{plan.description}</p>

          <div className="mb-6 flex h-[5.5rem] items-center text-primary">
            {plan.price && (
              <>
                <div className="mr-1 font-code text-sm text-n-4">Route</div>
                <div className="text-[5.5rem] font-bold leading-none">
                  {plan.price}
                </div>
              </>
            )}
          </div>

          <Button
            className="mb-6 w-full !min-w-0"
            href="/app"
            light={plan.premium}
            white={!plan.premium}
          >
            Get started
          </Button>

          <ul className="mt-auto">
            {plan.features.map((feature, j) => (
              <li
                key={`plan-${i}-feature-${j}`}
                className="flex items-start border-t border-stroke-1 py-5 dark:border-n-6"
              >
                <img
                  src={check}
                  alt=""
                  width={24}
                  height={24}
                  className="pointer-events-none select-none"
                />
                <p className="body-2 ml-4 text-secondary">{feature}</p>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </div>
  );
};

export default PricingList;
