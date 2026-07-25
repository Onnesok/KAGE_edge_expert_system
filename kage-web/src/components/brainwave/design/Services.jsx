"use client";

import Typewriter from "typewriter-effect";

import {
  brainwaveWhiteSymbol,
  gradient,
  loading,
  pause,
  play,
} from "@/lib/brainwave/assets";
import ChatBubbleWing from "@/components/brainwave/assets/svg/ChatBubbleWing";
import { useEffect, useRef, useState } from "react";

export const Gradient = () => {
  return (
    <div className="absolute top-0 -left-[10rem] w-[56.625rem] h-[56.625rem] opacity-50 mix-blend-color-dodge pointer-events-none">
      <img
        className="absolute top-1/2 left-1/2 w-[79.5625rem] max-w-[79.5625rem] h-[88.5625rem] -translate-x-1/2 -translate-y-1/2"
        src={gradient}
        width={1417}
        height={1417}
        alt="Gradient"
      />
    </div>
  );
};

export const PhotoChatMessage = () => {
  return (
    <div className="absolute top-4 right-4 max-w-[14rem] rounded-t-xl rounded-bl-xl border-default surface-raised px-4 py-3 font-code text-xs text-primary shadow-md sm:top-8 sm:right-8 sm:max-w-[18rem] sm:px-6 sm:py-4 sm:text-sm lg:top-16 lg:right-[8.75rem]">
      <Typewriter
        options={{
          strings: [
            "What is the room temperature?",
            "Show live CO₂ readings.",
            "Describe the camera scene.",
          ],
          autoStart: true,
          loop: true,
        }}
      />
      <ChatBubbleWing className="absolute left-full bottom-0" pathClassName="fill-white dark:fill-n-7" />
    </div>
  );
};

export const VideoChatMessage = ({ isPlaying }) => {
  return (
    <div className="absolute top-4 left-4 max-w-[12rem] rounded-t-xl rounded-br-xl border-default surface-raised py-2 pl-4 pr-2 pb-6 font-code text-xs text-primary shadow-md sm:top-8 sm:left-8 sm:max-w-[14rem] sm:text-sm md:max-w-[17.5rem]">
      <Typewriter
        options={{
          strings: isPlaying ? ["Video generating..."] : ["Video generated!"],
          cursor: isPlaying ? "|" : "",
          autoStart: true,
          deleteSpeed: isPlaying ? "natural" : Infinity,
          loop: isPlaying,
        }}
      />
      <div className="absolute -bottom-[1.125rem] left-5 flex h-[2.25rem] w-[2.25rem] items-center justify-center rounded-[0.75rem] bg-n-8 dark:bg-n-1">
        <img
          src={brainwaveWhiteSymbol}
          width={26}
          height={26}
          alt="Brainwave"
        />
      </div>
      <div className="tagline absolute right-2.5 bottom-1 text-[0.625rem] text-n-4 uppercase">
        {isPlaying ? (
          <img
            src={loading}
            alt="Loading"
            className="w-4 h-4 animate-spin pointer-events-none select-none"
          />
        ) : (
          <span>just now</span>
        )}
      </div>
      <ChatBubbleWing
        className="absolute right-full bottom-0 -scale-x-100"
        pathClassName="fill-white dark:fill-n-7"
      />
    </div>
  );
};

export const VideoBar = ({ isPlaying, setIsPlaying }) => {
  const [counter, setCounter] = useState(0);
  const progressRef = useRef(null);

  useEffect(() => {
    const interval = setInterval(() => {
      if (counter >= 100) setCounter(0);
      if (!isPlaying) return clearInterval(interval);

      progressRef.current.style.width = `${counter}%`;
      setCounter((oldCounter) => oldCounter + 0.5);
    }, 100);

    return () => clearInterval(interval);
  }, [counter, isPlaying]);

  return (
    <div className="absolute left-0 bottom-0 w-full flex items-center p-6">
      <img
        src={isPlaying ? pause : play}
        width={24}
        height={24}
        alt="Play"
        className="bw-icon dark:bw-icon-on-dark object-contain mr-3 cursor-pointer"
        onClick={() => setIsPlaying(!isPlaying)}
      />

      <div className="flex-1 bg-[#D9D9D9] dark:bg-n-6">
        <div ref={progressRef} className="h-0.5 bg-n-8 transition-all dark:bg-n-1" />
      </div>
    </div>
  );
};
