import { useEffect, useRef } from "react";
import type { Word } from "../types";
import { ChevronLeft, ChevronRight } from "./Icons";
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

  if (!word) return null;
  return (
    <Modal title={<span className="text-muted">{index + 1} / {n}</span>} onClose={onClose}>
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
