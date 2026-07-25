import { socials } from "@/constants/brainwave";
import Section from "@/components/brainwave/Section";

const Footer = () => {
  return (
    <Section crosses className="!px-0 !py-10">
      <div className="container flex flex-col items-center justify-between gap-8 sm:flex-row">
        <p className="caption text-center text-n-4 sm:text-left">
          <span className="font-serif text-xs font-semibold">&copy;</span>{" "}
          <span className="font-medium text-color-1">KAGE</span>{" "}
          {new Date().getFullYear()}. Prototypes for Humanity.
        </p>

        <ul className="flex flex-wrap justify-center gap-3">
          {socials.map((social) => (
            <a
              href={social.url}
              key={social.id}
              target="_blank"
              rel="noreferrer noopener"
              className="flex h-10 w-10 items-center justify-center rounded-full border-default surface-raised shadow-sm transition hover:surface-muted dark:shadow-none"
            >
              <img src={social.iconUrl} alt={social.title} width={16} height={16} />
            </a>
          ))}
        </ul>
      </div>
    </Section>
  );
};

export default Footer;
