"use client";

import { useState } from "react";
import { disablePageScroll, enablePageScroll } from "scroll-lock";

import MenuSvg from "@/components/brainwave/assets/svg/MenuSvg";
import ThemeToggle from "@/components/ThemeToggle";
import { links } from "@/config/brainwave";
import { navigation } from "@/constants/brainwave";
import Button from "@/components/brainwave/Button";
import { HambugerMenu } from "@/components/brainwave/design/Header";

const Header = () => {
  const [openNavigation, setOpenNavigation] = useState(false);

  const toggleNavigation = () => {
    if (openNavigation) {
      setOpenNavigation(false);
      enablePageScroll();
    } else {
      setOpenNavigation(true);
      disablePageScroll();
    }
  };

  const handleClick = () => {
    if (!openNavigation) return;
    enablePageScroll();
    setOpenNavigation(false);
  };

  return (
    <div
      className={`fixed top-0 left-0 z-50 w-full border-b border-stroke-1 dark:border-n-6 ${
        openNavigation
          ? "bg-white dark:bg-n-8"
          : "bg-white/90 backdrop-blur-sm dark:bg-n-8/90 dark:backdrop-blur-sm"
      }`}
    >
      <div className="flex items-center px-5 max-lg:py-4 lg:px-7.5 xl:px-10">
        <a className="block xl:mr-8" href="#hero">
          <span className="font-code text-lg font-bold uppercase tracking-[0.2em] text-primary md:text-xl">
            KAGE
          </span>
        </a>

        <nav
          className={`${
            openNavigation ? "flex" : "hidden"
          } fixed bottom-0 left-0 right-0 top-[4.5rem] bg-white dark:bg-n-8 lg:static lg:mx-auto lg:flex lg:bg-transparent`}
        >
          <div className="relative z-2 m-auto flex flex-col items-center justify-center lg:flex-row">
            {navigation.map((item) => (
              <a
                key={item.id}
                href={item.url}
                onClick={handleClick}
                className={`relative block px-6 py-6 font-code text-2xl uppercase text-primary transition-colors hover:text-color-1 md:py-8 lg:mr-0.25 lg:px-12 lg:text-xs lg:font-semibold lg:leading-5 lg:text-n-4 lg:hover:text-n-8 dark:lg:text-n-3 dark:lg:hover:text-n-1 ${
                  item.onlyMobile ? "lg:hidden" : ""
                }`}
              >
                {item.title}
              </a>
            ))}
          </div>

          <HambugerMenu />
        </nav>

        <div className="ml-auto flex items-center gap-2">
          <ThemeToggle />
          <Button className="hidden lg:flex" href={links.console} light>
            Launch console
          </Button>
          <Button
            onClick={toggleNavigation}
            className="lg:hidden text-primary"
            px="px-3"
          >
            <MenuSvg openNavigation={openNavigation} />
          </Button>
        </div>
      </div>
    </div>
  );
};

export default Header;
