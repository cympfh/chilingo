import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { playUrl, sleep, subscribeUserPlay, unlockAudio } from "../audio";
import type { Word } from "../types";
import { ChevronLeft, ChevronRight, LinkIcon, PauseIcon, PlayIcon, StopIcon } from "./Icons";
import { Modal } from "./Modal";
import { WordCard } from "./WordCard";

export type Autoplay = false | "playing" | "paused";

const GAP_MS = 400;

/** 眺めるモードで単語を1つずつ見る. 左右キーとスワイプで前後に動く */
export function Viewer({
  words,
  ids,
  index,
  setIndex,
  autoplay,
  onClose,
  onStopAutoplay,
  onPauseAutoplay,
  onResumeAutoplay,
  onStartAutoplay,
  onStars,
  onMemorized,
  onEdit,
}: {
  words: Word[];
  ids: number[];
  index: number;
  setIndex: (i: number) => void;
  autoplay: Autoplay;
  onClose: () => void;
  onStopAutoplay: () => void;
  onPauseAutoplay: () => void;
  onResumeAutoplay: () => void;
  onStartAutoplay: () => void;
  onStars: (w: Word, n: number) => void;
  onMemorized: (w: Word, v: boolean) => void;
  onEdit: (w: Word) => void;
}) {
  const word = words.find((w) => w.id === ids[index]);
  const n = ids.length;
  const go = (d: number) => {
    if (autoplay) onStopAutoplay();
    setIndex((index + d + n) % n);
  };
  const touch = useRef<number | null>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "ArrowLeft") go(-1);
      if (e.key === "ArrowRight") go(1);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  // スピーカーを押したら連続再生を止める (再生そのものは Speaker が行う)
  useEffect(() => {
    return subscribeUserPlay(() => {
      if (autoplay) onStopAutoplay();
    });
  }, [autoplay, onStopAutoplay]);

  const clipKey = word ? [word.zh, ...word.examples.map((e) => e.zh)].join("\0") : "";

  // 表示中の順で, 単語の音声のあとに例文を順に再生し, 終わったら次のカードへ. 最後で止める (ループしない)
  useEffect(() => {
    if (autoplay !== "playing" || !word) return;
    let cancelled = false;
    const texts = [word.zh, ...word.examples.map((e) => e.zh)].filter(Boolean);
    const run = async () => {
      for (let i = 0; i < texts.length; i++) {
        if (cancelled) return;
        const r = await playUrl(api.ttsUrl(texts[i]));
        if (r === "stopped" || cancelled) return;
        const s = await sleep(GAP_MS);
        if (s === "stopped" || cancelled) return;
      }
      if (cancelled) return;
      if (index + 1 < n) setIndex(index + 1);
      else onStopAutoplay();
    };
    void run();
    return () => {
      cancelled = true;
    };
    // word オブジェクト自体は星の変更でも新しいので, 漢字と例文だけを見る
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [autoplay, word?.id, clipKey, index, n, setIndex, onStopAutoplay]);

  const [copied, setCopied] = useState(false);
  const copyLink = async () => {
    // App が URL を #w/<uid> にしているので, 今の URL がこの単語へのリンクになる
    const url = new URL(`#w/${word!.uid}`, location.href).href;
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
      setTimeout(() => setCopied(false), 1600);
    } catch {
      prompt("この単語へのリンク", url);
    }
  };

  if (!word) return null;
  return (
    <Modal
      title={
        <span className="flex items-center gap-3">
          <span className="text-muted">
            {index + 1} / {n}
          </span>
          <button
            onClick={copyLink}
            className="inline-flex items-center gap-1 rounded-full border border-line px-2.5 py-1 text-xs font-medium text-muted hover:border-accent hover:text-accent"
          >
            <LinkIcon className="size-3.5" />
            {copied ? "コピーしました" : "リンク"}
          </button>
        </span>
      }
      onClose={onClose}
    >
      <div
        onTouchStart={(e) => (touch.current = e.touches[0].clientX)}
        onTouchEnd={(e) => {
          if (touch.current === null) return;
          const dx = e.changedTouches[0].clientX - touch.current;
          if (Math.abs(dx) > 60) go(dx < 0 ? 1 : -1);
          touch.current = null;
        }}
      >
        <WordCard key={word.id} word={word} onStars={(s) => onStars(word, s)} onMemorized={(v) => onMemorized(word, v)} onEdit={() => onEdit(word)} />
      </div>
      <div className="mt-4 flex flex-wrap items-center justify-center gap-2">
        {autoplay === "playing" ? (
          <>
            <button
              type="button"
              data-testid="autoplay-pause"
              onClick={onPauseAutoplay}
              className="inline-flex items-center gap-1.5 rounded-full border border-line px-3 py-1.5 text-sm hover:border-accent hover:text-accent"
            >
              <PauseIcon className="size-4" />
              一時停止
            </button>
            <button
              type="button"
              data-testid="autoplay-stop"
              onClick={onStopAutoplay}
              className="inline-flex items-center gap-1.5 rounded-full border border-line px-3 py-1.5 text-sm hover:border-accent hover:text-accent"
            >
              <StopIcon className="size-4" />
              停止
            </button>
          </>
        ) : autoplay === "paused" ? (
          <>
            <button
              type="button"
              data-testid="autoplay-resume"
              onClick={() => {
                unlockAudio();
                onResumeAutoplay();
              }}
              className="inline-flex items-center gap-1.5 rounded-full bg-accent px-3 py-1.5 text-sm font-medium text-accent-fg"
            >
              <PlayIcon className="size-4" />
              再開
            </button>
            <button
              type="button"
              data-testid="autoplay-stop"
              onClick={onStopAutoplay}
              className="inline-flex items-center gap-1.5 rounded-full border border-line px-3 py-1.5 text-sm hover:border-accent hover:text-accent"
            >
              <StopIcon className="size-4" />
              停止
            </button>
          </>
        ) : (
          <button
            type="button"
            data-testid="autoplay-start-here"
            onClick={() => {
              unlockAudio();
              onStartAutoplay();
            }}
            className="inline-flex items-center gap-1.5 rounded-full border border-line px-3 py-1.5 text-sm hover:border-accent hover:text-accent"
          >
            <PlayIcon className="size-4" />
            自動連続再生
          </button>
        )}
      </div>
      <div className="mt-4 grid grid-cols-2 gap-3 pb-2">
        <button onClick={() => go(-1)} className="inline-flex items-center justify-center gap-1 rounded-2xl border border-line py-3 font-medium hover:border-accent">
          <ChevronLeft /> 前へ
        </button>
        <button onClick={() => go(1)} className="inline-flex items-center justify-center gap-1 rounded-2xl bg-fg py-3 font-medium text-bg">
          次へ <ChevronRight />
        </button>
      </div>
    </Modal>
  );
}
