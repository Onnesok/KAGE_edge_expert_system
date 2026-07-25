import Tagline from "@/components/brainwave/Tagline";

const Heading = ({ className, title, text, tag }) => {
  return (
    <div
      className={`${
        className || ""
      } max-w-[50rem] mx-auto mb-12 lg:mb-20 md:text-center`}
    >
      {tag && <Tagline className="mb-4 md:justify-center">{tag}</Tagline>}
      {title && <h2 className="h2 text-primary">{title}</h2>}
      {text && <p className="body-2 mt-4 text-muted">{text}</p>}
    </div>
  );
};

export default Heading;
