import { useEffect, useMemo, useState } from "react";
import { unlockAudio } from "../audio";
import { matches, shuffle } from "../search";
import { POS_VALUES } from "../pos";
import type { Word } from "../types";
import { PlayIcon, SearchIcon, ShuffleIcon, XIcon } from "./Icons";
import { Pinyin } from "./Speaker";
import { Memorized } from "./Memorized";
import { Stars } from "./Stars";
import { Segmented } from "./Segmented";

export type Sort = "old" | "new" | "random" | "stars";
type MemFilter = "all" | "todo" | "done";
type PosFilter = "all" | "none" | (typeof POS_VALUES)[number];

function loadPosFilter(): PosFilter {
  const v = localStorage.getItem("chilingo.pos");
  if (v === "all" || v === "none") return v;
  if ((POS_VALUES as readonly string[]).includes(v || "")) return v as PosFilter;
  return "all";
}

/** 以前の "order" は古い順, "created" は新しい順として読む */
function loadSort(): Sort {
  const v = localStorage.getItem("chilingo.sort");
  if (v === "new" || v === "created") return "new";
  if (v === "random" || v === "stars") return v;
  return "old";
}

export function BrowseView({
  words,
  onOpen,
  onAutoplay,
  onStars,
  onMemorized,
}: {
  words: Word[];
  onOpen: (ids: number[], index: number) => void;
  onAutoplay: (ids: number[], index: number) => void;
  onStars: (w: Word, n: number) => void;
  onMemorized: (w: Word, v: boolean) => void;
}) {
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<Sort>(loadSort);
  const [minStars, setMinStars] = useState(0);
  const [mem, setMem] = useState<MemFilter>(() => (localStorage.getItem("chilingo.mem") as MemFilter) || "all");
  const [pos, setPos] = useState<PosFilter>(loadPosFilter);
  const [seed, setSeed] = useState(0);

  useEffect(() => localStorage.setItem("chilingo.mem", mem), [mem]);
  useEffect(() => localStorage.setItem("chilingo.pos", pos), [pos]);

  useEffect(() => localStorage.setItem("chilingo.sort", sort), [sort]);

  // ランダム順は, シャッフルを押すか単語が増減したときだけ並べ直す (星を変えても動かない)
  const idKey = words.map((w) => w.id).join(",");
  const randomOrder = useMemo(() => shuffle(words.map((w) => w.id)), [idKey, seed]); // eslint-disable-line react-hooks/exhaustive-deps

  const list = useMemo(() => {
    const byId = new Map(words.map((w) => [w.id, w]));
    let xs: Word[];
    if (sort === "random") xs = randomOrder.map((id) => byId.get(id)!).filter(Boolean);
    else if (sort === "stars") xs = [...words].sort((a, b) => b.stars - a.stars || a.id - b.id);
    else if (sort === "new")
      xs = [...words].sort((a, b) => (b.created_at || "").localeCompare(a.created_at || "") || b.id - a.id);
    else xs = [...words].sort((a, b) => (a.created_at || "").localeCompare(b.created_at || "") || a.id - b.id);
    return xs.filter(
      (w) =>
        w.stars >= minStars &&
        (mem === "all" || w.memorized === (mem === "done")) &&
        (pos === "all" || (pos === "none" ? !w.pos : w.pos === pos)) &&
        matches(w, query),
    );
  }, [words, sort, randomOrder, minStars, mem, pos, query]);

  const ids = list.map((w) => w.id);

  return (
    <div>
      <div className="sticky top-14 z-20 -mx-4 border-b border-line/70 bg-bg/85 px-4 pb-3 pt-3 backdrop-blur-xl sm:top-16">
        <label className="flex items-center gap-2 rounded-2xl border border-line bg-surface px-3.5 py-2.5 focus-within:border-accent">
          <SearchIcon className="size-5 text-muted" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="漢字, ピンイン (声調なしで OK), 日本語で検索"
            className="w-full bg-transparent outline-none placeholder:text-muted"
            enterKeyHint="search"
          />
          {query && (
            <button onClick={() => setQuery("")} className="text-muted hover:text-fg" aria-label="検索を消す">
              <XIcon className="size-4" />
            </button>
          )}
        </label>
        <div className="mt-2.5 flex flex-wrap items-center gap-2">
          <Segmented
            value={sort}
            onChange={setSort}
            options={[
              { value: "old", label: "古い順" },
              { value: "new", label: "新しい順" },
              { value: "random", label: "ランダム" },
              { value: "stars", label: "星順" },
            ]}
          />
          {sort === "random" && (
            <button
              onClick={() => setSeed((s) => s + 1)}
              className="inline-flex items-center gap-1.5 rounded-full border border-line px-3 py-1.5 text-sm hover:border-accent hover:text-accent"
            >
              <ShuffleIcon className="size-4" />
              混ぜ直す
            </button>
          )}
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
          <Segmented
            value={mem}
            onChange={setMem}
            options={[
              { value: "all", label: "全部" },
              { value: "todo", label: "まだ" },
              { value: "done", label: "覚えた" },
            ]}
          />
          <label className="inline-flex items-center gap-1.5 text-sm text-muted">
            品詞
            <select
              value={pos}
              onChange={(e) => setPos(e.target.value as PosFilter)}
              aria-label="品詞で絞り込む"
              className="rounded-full border border-line bg-surface px-3 py-1.5 text-sm text-fg outline-none focus:border-accent"
            >
              <option value="all">すべて</option>
              <option value="none">未設定</option>
              {POS_VALUES.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>
          </label>
          {list.length > 0 && (
            <button
              type="button"
              data-testid="autoplay-start"
              onClick={() => {
                unlockAudio();
                onAutoplay(ids, 0);
              }}
              className="inline-flex items-center gap-1.5 rounded-full border border-line px-3 py-1.5 text-sm hover:border-accent hover:text-accent"
            >
              <PlayIcon className="size-4" />
              自動連続再生
            </button>
          )}
          <span className="ml-auto text-sm text-muted">{list.length} 語</span>
        </div>
      </div>

      {list.length === 0 ? (
        <p className="py-20 text-center text-muted">該当する単語がありません</p>
      ) : (
        <ul className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {list.map((w, i) => (
            <li key={w.id}>
              <div
                role="button"
                tabIndex={0}
                onClick={() => onOpen(ids, i)}
                onKeyDown={(e) => e.key === "Enter" && onOpen(ids, i)}
                className="group flex h-full cursor-pointer flex-col rounded-2xl border border-line bg-surface p-4 transition hover:-translate-y-0.5 hover:border-accent/60 hover:shadow-lg hover:shadow-black/10 active:scale-[0.99]"
              >
                <div className="flex items-start justify-between gap-2">
                  <span className={`han font-bold tracking-wide ${[...w.zh].length > 6 ? "text-xl" : "text-3xl"}`}>{w.zh}</span>
                  <Stars value={w.stars} onChange={(n) => onStars(w, n)} size="sm" />
                </div>
                <Pinyin pinyin={w.pinyin} zh={w.zh} size="sm" className="mt-1.5" />
                {w.pos && <p className="mt-1 text-xs text-muted">{w.pos}</p>}
                <p className="mt-1.5 line-clamp-2">{w.ja}</p>
                <div className="mt-auto flex items-center justify-between gap-2 pt-2.5">
                  <span className="text-xs text-muted">{w.examples.length > 0 ? `例文 ${w.examples.length}` : ""}</span>
                  <Memorized value={w.memorized} onChange={(v) => onMemorized(w, v)} size="sm" />
                </div>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
