import { companyLogos } from "@/constants/brainwave";

const CompanyLogos = ({ className }) => {
  return (
    <div className={className}>
      <h5 className="tagline mb-6 text-center text-n-4 dark:text-n-3">
        Helping people create beutiful content at
      </h5>
      <ul className="flex">
        {companyLogos.map((logo, i) => (
          <li
            key={i}
            className="flex items-center justify-center flex-1 h-[8.5rem]"
          >
            <img src={logo} width={134} height={28} alt={`Logo-${i}`} className="opacity-60 dark:opacity-40" />
          </li>
        ))}
      </ul>
    </div>
  );
};

export default CompanyLogos;
