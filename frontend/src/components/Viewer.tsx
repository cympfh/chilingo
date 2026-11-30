import { useEffect, useRef, useState } from "react";
import type { Word } from "../types";
import { ChevronLeft, ChevronRight, LinkIcon } from "./Icons";
import { Modal } from "./Modal";
import { WordCard } from "./WordCard";

/** 眺めるモードで単語を1つずつ見る. 左右キーとスワイプで前後に動く */
export function Viewer({
  words,
  ids,
  index,
  setIndex,
  onClose,
  onStars,
  onMemorized,
  onEdit,
}: {
  words: Word[];
  ids: number[];
  index: number;
  setIndex: (i: number) => void;
  onClose: () => void;
  onStars: (w: Word, n: number) => void;
  onMemorized: (w: Word, v: boolean) => void;
  onEdit: (w: Word) => void;
}) {
  const word = words.find((w) => w.id === ids[index]);
  const n = ids.length;
  const go = (d: number) => setIndex((index + d + n) % n);
  const touch = useRef<number | null>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "ArrowLeft") go(-1);
      if (e.key === "ArrowRight") go(1);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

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
          <span className="text-muted">{index + 1} / {n}</span>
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
      <div className="mt-6 grid grid-cols-2 gap-3 pb-2">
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
