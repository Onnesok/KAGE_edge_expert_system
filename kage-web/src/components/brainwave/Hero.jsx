"use client";

import { useRef } from "react";
import { ScrollParallax } from "react-just-parallax";
import Typewriter from "typewriter-effect";

import { curve, heroBackground, robot } from "@/lib/brainwave/assets";
import { heroIcons, heroRotating, KAGE_TAGLINE } from "@/constants/brainwave";
import CompanyLogos from "@/components/brainwave/CompanyLogos";
import {
  BackgroundCircles,
  BottomLine,
} from "@/components/brainwave/design/Hero";
import Generating from "@/components/brainwave/Generating";
import Notification from "@/components/brainwave/Notification";
import Section from "@/components/brainwave/Section";

const Hero = () => {
  const parallaxRef = useRef(null);

  return (
    <Section
      className="-mt-[5.25rem] overflow-visible pt-28 md:pt-[12rem]"
      crosses
      crossesOffset="lg:translate-y-[5.25rem]"
      customPaddings
      id="hero"
    >
      <div ref={parallaxRef} className="container relative overflow-visible">
        <div className="relative z-1 mx-auto mb-10 max-w-[62rem] px-2 text-center md:mb-20 lg:mb-[6rem]">
          <h1 className="h1 mb-4 text-primary md:mb-6">
            Governed agentic care for
            <br />
            <span className="inline-block min-h-[1.15em]">
              <Typewriter
                options={{
                  strings: heroRotating,
                  autoStart: true,
                  loop: true,
                  delay: 50,
                  deleteSpeed: 40,
                }}
                wrapperClassName="hero-typewriter"
                cursorClassName="hero-typewriter-cursor"
              />
            </span>
          </h1>

          <p className="body-1 mx-auto mb-6 max-w-3xl text-n-4 lg:mb-8">
            {KAGE_TAGLINE} — live ELSA sensors, local models, and auditable
            routing in{" "}
            <span className="relative inline-block font-semibold text-primary">
              KAGE
              <img
                src={curve}
                className="pointer-events-none absolute top-full left-0 w-full select-none xl:-mt-2"
                width={624}
                height={28}
                alt=""
              />
            </span>
            .
          </p>

          <a
            href="/app"
            className="inline-flex h-14 min-w-[15rem] items-center justify-center rounded-2xl bg-n-8 px-10 font-code text-sm font-bold uppercase tracking-[0.2em] text-n-1 shadow-[0_12px_40px_rgba(15,23,42,0.18)] transition hover:bg-n-5 dark:bg-n-1 dark:text-n-8 dark:hover:bg-n-2 md:h-16 md:min-w-[18rem] md:px-12 md:text-base"
          >
            Get started
          </a>
        </div>

        <div className="relative mx-auto max-w-[23rem] overflow-visible md:max-w-5xl xl:mb-24">
          <div className="relative z-1 overflow-visible rounded-2xl border border-stroke-1 shadow-[0_20px_60px_rgba(15,23,42,0.08)] dark:border-n-6 dark:shadow-none">
            <div className="relative overflow-visible rounded-[1rem] bg-n-8">
              <div className="h-[1.4rem] rounded-t-[0.9rem] bg-n-10" />

              <div className="relative aspect-[33/40] overflow-visible rounded-b-[0.9rem] md:aspect-[688/490] lg:aspect-[1024/490]">
                <div className="absolute inset-0 overflow-hidden rounded-b-[0.9rem]">
                  <img
                    src={robot}
                    className="pointer-events-none w-full translate-y-[8%] scale-[1.7] select-none md:-translate-y-[10%] md:scale-100 lg:-translate-y-[23%]"
                    width={1024}
                    height={490}
                    alt="KAGE console"
                  />
                </div>

                <Generating className="absolute bottom-5 left-4 right-4 z-10 md:bottom-8 md:left-1/2 md:right-auto md:w-[31rem] md:-translate-x-1/2" />

                <ScrollParallax isAbsolutelyPositioned>
                  <ul className="absolute -left-[3rem] bottom-[6rem] z-10 hidden rounded-2xl border border-n-1/10 bg-n-9/40 px-1 py-1 backdrop-blur md:-left-[5.5rem] md:bottom-[7.5rem] lg:flex">
                    {heroIcons.map((icon, index) => (
                      <li className="p-4 md:p-5" key={index}>
                        <img src={icon} width={24} height={25} alt="" />
                      </li>
                    ))}
                  </ul>
                </ScrollParallax>

                <ScrollParallax isAbsolutelyPositioned>
                  <Notification
                    className="absolute -right-[3rem] bottom-[9rem] z-10 hidden w-[16rem] md:-right-[5.5rem] md:bottom-[11rem] md:w-[18rem] lg:flex"
                    title="Route: environmental"
                  />
                </ScrollParallax>
              </div>
            </div>
          </div>

          <div className="pointer-events-none absolute -top-[54%] left-1/2 -z-10 w-[234%] -translate-x-1/2 opacity-[0.08] md:-top-[46%] md:w-[138%] lg:-top-[104%]">
            <img
              src={heroBackground}
              className="pointer-events-none w-full select-none"
              width={1440}
              height={1800}
              alt=""
            />
          </div>

          <div className="hidden md:block">
            <BackgroundCircles parallaxRef={parallaxRef} />
          </div>
        </div>

        <CompanyLogos className="relative z-10 mt-16 hidden lg:mt-20 lg:block" />
      </div>

      <BottomLine />
    </Section>
  );
};

export default Hero;
