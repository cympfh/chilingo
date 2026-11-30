import type { Word } from "./types";

/** サーバーの chilingo.pinyin.normalize と同じ: 声調記号と空白を外し, ü/v を u にする */
export function normalize(s: string): string {
  return s
    .toLowerCase()
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/v/g, "u")
    .replace(/[\s'·]+/g, "");
}

const noDigits = (s: string) => s.replace(/[0-9]/g, "");

export function matches(w: Word, query: string): boolean {
  const q = normalize(query);
  if (!q) return true;
  const qp = noDigits(q);
  return (
    normalize(w.zh).includes(q) ||
    normalize(w.ja).includes(q) ||
    (qp !== "" && noDigits(normalize(w.pinyin)).includes(qp)) ||
    w.examples.some((e) => normalize(e.zh).includes(q) || normalize(e.ja).includes(q))
  );
}

export function shuffle<T>(xs: T[]): T[] {
  const a = [...xs];
  for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
}

/** 漢字の長さに合わせた文字の大きさ. 長い文が画面からはみ出さないようにする */
export function hanSize(zh: string, big = false): string {
  const n = [...zh].length;
  if (n <= 4) return big ? "text-7xl" : "text-6xl sm:text-7xl";
  if (n <= 7) return big ? "text-5xl sm:text-6xl" : "text-5xl";
  if (n <= 12) return "text-3xl sm:text-4xl";
  return "text-2xl sm:text-3xl";
}
