"use client";

import { useState } from "react";
import { service1, service2, service3, check } from "@/lib/brainwave/assets";
import { brainwaveServices, brainwaveServicesIcons } from "@/constants/brainwave";
import Generating from "@/components/brainwave/Generating";
import Heading from "@/components/brainwave/Heading";
import Section from "@/components/brainwave/Section";
import { curve } from "@/lib/brainwave/assets";
import {
  PhotoChatMessage,
  VideoBar,
  VideoChatMessage,
} from "@/components/brainwave/design/Services";

const Services = () => {
  const [isPlaying, setIsPlaying] = useState(true);

  return (
    <Section id="how-to-use">
      <div className="container">
        <Heading
          title={
            <>
              Agent orchestration for{" "}
              <span className="inline-block relative font-semibold">
                caregivers
                <img
                  src={curve}
                  className="absolute top-full left-0 w-full xl:-mt-2 pointer-events-none select-none"
                  width={624}
                  height={28}
                  alt=""
                />
              </span>
            </>
          }
          text="KAGE routes every turn through governed tools — sensors, VLM, health, and web."
        />

        <div className="relative space-y-5">
          {/* Service 1 */}
          <div className="light-card relative flex min-h-[28rem] flex-col overflow-hidden p-6 md:min-h-[36rem] md:p-12 lg:flex-row lg:items-center lg:p-16 xl:min-h-[40rem]">
            <div className="pointer-events-none absolute inset-0 select-none opacity-20 md:opacity-30">
              <img
                className="h-full w-full object-cover object-left-top md:object-right"
                width={800}
                height={730}
                alt=""
                src={service1}
              />
            </div>
            <div className="relative z-1 mt-auto w-full max-w-md lg:ml-auto lg:mt-0">
              <h4 className="h4 mb-3 text-primary md:mb-4">Governed orchestration</h4>
              <p className="body-2 mb-6 text-n-4 md:mb-8">
                Six-route classifier selects the right model and tools per turn.
              </p>
              <ul className="body-2">
                {brainwaveServices.map((item, i) => (
                  <li
                    key={i}
                    className="flex items-start border-t border-default py-3 text-secondary md:py-4 dark:border-n-6"
                  >
                    <img width={24} height={24} src={check} alt="" />
                    <p className="ml-4">{item}</p>
                  </li>
                ))}
              </ul>
            </div>
            <Generating className="absolute bottom-4 left-4 right-4 md:bottom-8 md:left-8 md:right-auto md:w-80" />
          </div>

          {/* Service 2 & 3 */}
          <div className="relative z-1 grid gap-5 lg:grid-cols-2">
            <div className="light-card relative min-h-[20rem] overflow-hidden md:min-h-[28rem]">
              <div className="absolute inset-0 opacity-25">
                <img
                  src={service2}
                  alt=""
                  className="h-full w-full object-cover pointer-events-none select-none"
                  width={630}
                  height={750}
                />
              </div>
              <div className="absolute inset-0 flex flex-col justify-end bg-gradient-to-t from-white via-white/80 to-transparent p-6 dark:from-n-8 dark:via-n-8/80 md:p-10">
                <h4 className="h4 mb-3 text-primary">Sensor + VLM context</h4>
                <p className="body-2 text-n-4">
                  Live ELSA readings and camera scene summaries in one console.
                </p>
              </div>
              <PhotoChatMessage />
            </div>

            <div className="light-card overflow-hidden p-4 md:p-5">
              <div className="px-2 py-6 md:px-4 md:py-8">
                <h4 className="h4 mb-3 text-primary">Tool orchestration</h4>
                <p className="body-2 mb-6 text-n-4">
                  20+ governed tools — search, files, voice, camera, anomaly.
                </p>
                <ul className="flex flex-wrap items-center gap-2 md:justify-between">
                  {brainwaveServicesIcons.map((icon, i) => (
                    <li
                      key={i}
                      className="flex h-10 w-10 items-center justify-center rounded-2xl surface-soft md:h-12 md:w-12"
                    >
                      <div>
                        <img src={icon} width={22} height={22} alt="" className="bw-icon dark:bw-icon-on-dark" />
                      </div>
                    </li>
                  ))}
                </ul>
              </div>

              <div className="relative h-48 overflow-hidden rounded-xl border-default surface-muted md:h-64">
                <img
                  src={service3}
                  className={`h-full w-full object-cover ${isPlaying && "animate-pulse"} pointer-events-none select-none opacity-80`}
                  width={520}
                  height={400}
                  alt=""
                />
                <VideoChatMessage isPlaying={isPlaying} />
                <VideoBar isPlaying={isPlaying} setIsPlaying={setIsPlaying} />
              </div>
            </div>
          </div>
        </div>
      </div>
    </Section>
  );
};

export default Services;
