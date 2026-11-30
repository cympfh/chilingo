import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { beginUserPlayback, playUrl, stopAudio } from "../audio";
import { SpeakerIcon } from "./Icons";

/** 押すと text (漢字) の発音を再生する. ピンインの右に必ず置く */
export function Speaker({
  text,
  size = "md",
  autoPlay = false,
  className = "",
}: {
  text: string;
  size?: "sm" | "md" | "lg" | "xl";
  autoPlay?: boolean;
  className?: string;
}) {
  const [state, setState] = useState<"idle" | "loading" | "playing" | "error">("idle");
  const mounted = useRef(true);
  const mine = useRef(false);

  const play = (fromUser = true) => {
    if (fromUser) beginUserPlayback();
    mine.current = true;
    setState("loading");
    playUrl(api.ttsUrl(text), {
      onPlaying: () => {
        if (mounted.current && mine.current) setState("playing");
      },
    }).then((r) => {
      if (!mounted.current || !mine.current) return;
      mine.current = false;
      setState(r === "stopped" ? "idle" : "idle");
    });
  };

  useEffect(() => {
    mounted.current = true;
    if (autoPlay) play(false);
    return () => {
      mounted.current = false;
      if (mine.current) {
        mine.current = false;
        stopAudio();
      }
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [text, autoPlay]);

  const dims = {
    sm: "size-7 [&_svg]:size-4",
    md: "size-9 [&_svg]:size-5",
    lg: "size-11 [&_svg]:size-6",
    xl: "size-28 [&_svg]:size-12",
  }[size];

  return (
    <button
      type="button"
      onClick={(e) => {
        e.stopPropagation();
        play(true);
      }}
      title="発音を聞く"
      aria-label={`${text} の発音を聞く`}
      className={`inline-flex items-center justify-center rounded-full transition active:scale-90 ${dims} ${
        state === "error"
          ? "bg-accent/15 text-accent"
          : state === "playing"
            ? "bg-accent text-accent-fg"
            : "bg-surface2 text-fg hover:bg-accent/15 hover:text-accent"
      } ${state === "loading" ? "animate-pulse" : ""} ${className}`}
    >
      <SpeakerIcon />
    </button>
  );
}

/** ピンインと, その右のスピーカー */
export function Pinyin({
  pinyin,
  zh,
  size = "md",
  className = "",
}: {
  pinyin: string;
  zh: string;
  size?: "sm" | "md" | "lg";
  className?: string;
}) {
  const text = { sm: "text-sm", md: "text-base", lg: "text-2xl" }[size];
  return (
    <span className={`inline-flex items-center gap-2 ${className}`}>
      <span className={`${text} font-medium tracking-wide text-muted`}>{pinyin}</span>
      <Speaker text={zh} size={size === "lg" ? "lg" : size === "md" ? "md" : "sm"} />
    </span>
  );
}
