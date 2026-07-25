import brackets from "@/components/brainwave/assets/svg/Brackets";

const Tagline = ({ className, children }) => {
  return (
    <div className={`tagline flex items-center ${className || ""}`}>
      {brackets("left")}
      <div className="mx-3 text-n-3 dark:text-n-4">{children}</div>
      {brackets("right")}
    </div>
  );
};

export default Tagline;
