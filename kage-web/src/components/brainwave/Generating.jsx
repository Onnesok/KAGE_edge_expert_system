import { loading } from "@/lib/brainwave/assets";

const Generating = ({ className }) => {
  return (
    <div
      className={`flex h-[3.5rem] items-center rounded-[1.7rem] bg-n-8/80 px-6 text-base text-n-1 backdrop-blur-sm ${
        className || ""
      }`}
    >
      <img
        src={loading}
        alt="Loading"
        className="mr-4 h-5 w-5 animate-spin pointer-events-none select-none"
      />
      <span className="animate-pulse">Routing agent...</span>
    </div>
  );
};

export default Generating;
