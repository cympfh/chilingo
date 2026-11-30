import { useCallback, useEffect, useMemo, useState } from "react";
import { hanSize, shuffle } from "../search";
import type { Word } from "../types";
import { CheckIcon, ChevronLeft, EyeIcon, ShuffleIcon } from "./Icons";
import { Segmented } from "./Segmented";
import { Pinyin, Speaker } from "./Speaker";
import { WordCard } from "./WordCard";

type Kind = "zh" | "pinyin" | "audio" | "ja";
const KINDS: { value: Kind; label: string }[] = [
  { value: "zh", label: "漢字" },
  { value: "pinyin", label: "ピンイン" },
  { value: "audio", label: "音声" },
  { value: "ja", label: "日本語" },
];

const load = <T,>(k: string, d: T): T => {
  try {
    const v = localStorage.getItem(k);
    return v ? (JSON.parse(v) as T) : d;
  } catch {
    return d;
  }
};

type Item = { id: number; kind: Kind };

export function TestView({
  words,
  onStars,
  onMemorized,
  canWrite,
  onEdit,
}: {
  words: Word[];
  onStars: (w: Word, n: number) => void;
  onMemorized: (w: Word, v: boolean) => void;
  canWrite: boolean;
  onEdit?: (w: Word) => void;
}) {
  const [minStars, setMinStars] = useState<number>(() => load("chilingo.test.min", 0));
  const [onlyTodo, setOnlyTodo] = useState<boolean>(() => load("chilingo.test.todo", false));
  const [kinds, setKinds] = useState<Kind[]>(() => load("chilingo.test.kinds", ["zh", "pinyin", "audio", "ja"]));
  const [deck, setDeck] = useState<Item[]>([]);
  const [pos, setPos] = useState(0);
  const [revealed, setRevealed] = useState(false);

  useEffect(() => localStorage.setItem("chilingo.test.min", JSON.stringify(minStars)), [minStars]);
  useEffect(() => localStorage.setItem("chilingo.test.todo", JSON.stringify(onlyTodo)), [onlyTodo]);
  useEffect(() => localStorage.setItem("chilingo.test.kinds", JSON.stringify(kinds)), [kinds]);

  const pool = useMemo(
    () => words.filter((w) => w.stars >= minStars && !(onlyTodo && w.memorized)),
    [words, minStars, onlyTodo],
  );
  // 作り直すのは範囲・出題形式を変えたときと単語が増減したときだけ.
  // 出題中に星や覚えたを変えても, 今の一周はそのまま続ける
  const idKey = words.map((w) => w.id).join(",");

  const reshuffle = useCallback(() => {
    setDeck(
      shuffle(pool.map((w) => w.id)).map((id) => ({ id, kind: kinds[Math.floor(Math.random() * kinds.length)] })),
    );
    setPos(0);
    setRevealed(false);
  }, [pool, kinds]);

  useEffect(reshuffle, [idKey, minStars, onlyTodo, kinds.join(",")]); // eslint-disable-line react-hooks/exhaustive-deps

  const item = deck[pos];
  const word = item ? words.find((w) => w.id === item.id) : undefined;
  const done = deck.length > 0 && pos >= deck.length;

  const next = () => {
    setPos((p) => p + 1);
    setRevealed(false);
  };
  const mark = (v: boolean) => {
    if (word) onMemorized(word, v);
    next();
  };
  const prev = () => {
    setPos((p) => Math.max(0, p - 1));
    setRevealed(false);
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement).closest("input,textarea,[role=dialog]")) return;
      if (e.key === " " || e.key === "Enter") {
        e.preventDefault();
        if (done) reshuffle();
        else if (revealed) next();
        else setRevealed(true);
      }
      if (e.key === "ArrowLeft") prev();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const toggleKind = (k: Kind) =>
    setKinds((ks) => (ks.includes(k) ? (ks.length > 1 ? ks.filter((x) => x !== k) : ks) : [...ks, k]));

  return (
    <div className="mx-auto max-w-xl">
      <div className="mt-4 flex flex-col gap-3 rounded-2xl border border-line bg-surface p-3.5">
        <div className="flex flex-wrap items-center gap-2">
          <span className="w-16 text-sm text-muted">範囲</span>
          <Segmented
            value={String(minStars)}
            onChange={(v) => setMinStars(Number(v))}
            options={[
              { value: "0", label: "すべて" },
              { value: "1", label: "★1+" },
              { value: "2", label: "★2+" },
              { value: "3", label: "★3" },
            ]}
          />
          <button
            onClick={() => setOnlyTodo((v) => !v)}
            aria-pressed={onlyTodo}
            className={`inline-flex items-center gap-1 rounded-full border px-3 py-1.5 text-sm font-medium transition ${
              onlyTodo ? "border-ok/60 bg-ok/15 text-ok" : "border-line text-muted hover:text-fg"
            }`}
          >
            <CheckIcon className="size-4" />
            まだのものだけ
          </button>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <span className="w-16 text-sm text-muted">出題</span>
          {KINDS.map((k) => (
            <button
              key={k.value}
              onClick={() => toggleKind(k.value)}
              className={`rounded-full border px-3 py-1.5 text-sm font-medium transition ${
                kinds.includes(k.value) ? "border-accent bg-accent/15 text-accent" : "border-line text-muted hover:text-fg"
              }`}
            >
              {k.label}
            </button>
          ))}
        </div>
      </div>

      {pool.length === 0 ? (
        <p className="py-20 text-center text-muted">この範囲には単語がありません. 星を付けるか, 範囲を広げてください</p>
      ) : done ? (
        <div className="pop mt-6 rounded-3xl border border-line bg-surface p-10 text-center">
          <p className="text-2xl font-bold">一周しました</p>
          <p className="mt-2 text-muted">{deck.length} 語</p>
          <button onClick={reshuffle} className="mt-6 inline-flex items-center gap-2 rounded-2xl bg-accent px-6 py-3 font-semibold text-accent-fg">
            <ShuffleIcon /> もう一周
          </button>
        </div>
      ) : (
        word &&
        item && (
          <>
            <div className="mt-5 flex items-center gap-3 text-sm text-muted">
              <span className="tabular-nums">
                {pos + 1} / {deck.length}
              </span>
              <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-surface2">
                <div className="h-full rounded-full bg-accent transition-all" style={{ width: `${((pos + 1) / deck.length) * 100}%` }} />
              </div>
              <button onClick={reshuffle} className="rounded-full p-1.5 hover:bg-surface2 hover:text-fg" title="混ぜ直す" aria-label="混ぜ直す">
                <ShuffleIcon className="size-4" />
              </button>
            </div>

            <div className="mt-3 min-h-[19rem] rounded-3xl border border-line bg-surface p-5 shadow-xl shadow-black/5 sm:p-7">
              {revealed ? (
                <WordCard
                  key={`card-${pos}`}
                  word={word}
                  onStars={(n) => onStars(word, n)}
                  onMemorized={(v) => onMemorized(word, v)}
                  onEdit={onEdit ? () => onEdit(word) : undefined}
                />
              ) : (
                <Prompt key={`p-${pos}`} word={word} kind={item.kind} />
              )}
            </div>

            <div className="sticky bottom-0 -mx-4 mt-4 grid grid-cols-[auto_1fr] gap-3 bg-gradient-to-t from-bg via-bg/95 to-transparent px-4 pt-4 safe-bottom">
              <button
                onClick={prev}
                disabled={pos === 0}
                className="inline-flex items-center justify-center rounded-2xl border border-line px-4 py-4 disabled:opacity-40"
                aria-label="前へ"
              >
                <ChevronLeft />
              </button>
              {revealed && canWrite ? (
                <div className="grid grid-cols-2 gap-3">
                  <button
                    onClick={() => mark(false)}
                    className="rounded-2xl border border-line bg-surface py-4 text-lg font-semibold active:scale-[0.98]"
                  >
                    まだ
                  </button>
                  <button
                    onClick={() => mark(true)}
                    className="inline-flex items-center justify-center gap-2 rounded-2xl bg-ok py-4 text-lg font-semibold text-bg shadow-lg shadow-ok/25 active:scale-[0.98]"
                  >
                    <CheckIcon /> 覚えた
                  </button>
                </div>
              ) : revealed ? (
                <button onClick={next} className="rounded-2xl bg-fg py-4 text-lg font-semibold text-bg active:scale-[0.98]">
                  次へ
                </button>
              ) : (
                <button
                  onClick={() => setRevealed(true)}
                  className="inline-flex items-center justify-center gap-2 rounded-2xl bg-accent py-4 text-lg font-semibold text-accent-fg shadow-lg shadow-accent/25 active:scale-[0.98]"
                >
                  <EyeIcon /> 確認
                </button>
              )}
            </div>
          </>
        )
      )}
    </div>
  );
}

function Prompt({ word, kind }: { word: Word; kind: Kind }) {
  const label = KINDS.find((k) => k.value === kind)!.label;
  return (
    <div className="pop flex min-h-[16rem] flex-col items-center justify-center text-center">
      <span className="mb-6 rounded-full bg-surface2 px-3 py-1 text-xs font-semibold tracking-widest text-muted">{label}</span>
      {kind === "zh" && <p className={`han ${hanSize(word.zh, true)} font-bold leading-tight tracking-wider`}>{word.zh}</p>}
      {kind === "pinyin" && <Pinyin pinyin={word.pinyin} zh={word.zh} size="lg" className="[&>span:first-child]:text-4xl [&>span:first-child]:text-fg" />}
      {kind === "ja" && <p className="text-3xl font-semibold">{word.ja}</p>}
      {kind === "audio" && (
        <>
          <Speaker text={word.zh} size="xl" autoPlay />
          <p className="mt-4 text-sm text-muted">押すともう一度聞けます</p>
        </>
      )}
    </div>
  );
}
