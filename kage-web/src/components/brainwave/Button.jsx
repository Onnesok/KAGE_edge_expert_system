"use client";

import ButtonSvg from "@/components/brainwave/assets/svg/ButtonSvg";

const Button = ({
  className,
  href,
  onClick,
  children,
  px,
  white,
  light,
  large,
  xlarge,
  jumbo,
  external,
  type = "button",
}) => {
  const textColor = white
    ? "text-n-8"
    : light
      ? "text-n-8 dark:text-n-1"
      : "text-n-1 dark:text-n-8";

  const svgSize = jumbo ? "jumbo" : xlarge || large ? "xlarge" : "default";

  const sizeClasses = jumbo
    ? "h-[5.5rem] min-w-0 w-full !text-lg !font-bold !tracking-wide"
    : xlarge
      ? "h-20 min-w-[16rem] !text-base !tracking-[0.08em]"
      : large
        ? "h-14 min-w-[14rem] !text-sm !tracking-[0.18em]"
        : "h-11";

  const classes = [
    "button relative inline-flex items-center justify-center transition-colors hover:text-color-1",
    sizeClasses,
    px ||
      (jumbo ? "px-8" : xlarge ? "px-12" : large ? "px-10" : "px-7"),
    textColor,
    white ? "shadow-[0_2px_12px_rgba(15,23,42,0.08)]" : "",
    className || "",
  ].join(" ");

  const spanClasses = "relative z-10";

  const renderButton = () => (
    <button type={type} className={classes} onClick={onClick}>
      <span className={spanClasses}>{children}</span>
      {ButtonSvg(white, svgSize)}
    </button>
  );

  const renderLink = () => (
    <a
      href={href}
      className={classes}
      target={external ? "_blank" : "_self"}
      rel={external ? "noreferrer noopener" : undefined}
    >
      <span className={spanClasses}>{children}</span>
      {ButtonSvg(white, svgSize)}
    </a>
  );

  return href ? renderLink() : renderButton();
};

export default Button;
