interface BrainwaveIconProps {
  src: string;
  alt?: string;
  size?: number;
  variant?: "tab-active" | "tab-inactive" | "on-light" | "on-dark";
  className?: string;
}

const variantClass: Record<NonNullable<BrainwaveIconProps["variant"]>, string> = {
  /* Active tabs sit on accent green — force white glyph */
  "tab-active": "brightness-0 invert opacity-100",
  "tab-inactive": "brightness-0 opacity-55 dark:brightness-100 dark:opacity-75",
  /* Adaptive: black on light surfaces, white on dark */
  "on-light": "bw-icon",
  "on-dark": "bw-icon dark:bw-icon-on-dark",
};

export default function BrainwaveIcon({
  src,
  alt = "",
  size = 22,
  variant = "on-light",
  className = "",
}: BrainwaveIconProps) {
  return (
    <img
      src={src}
      width={size}
      height={size}
      alt={alt}
      className={`shrink-0 ${variantClass[variant]} ${className}`}
    />
  );
}
