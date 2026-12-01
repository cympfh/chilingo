import { hanSize } from "../search";
import type { Word } from "../types";
import { PencilIcon } from "./Icons";
import { Pinyin } from "./Speaker";
import { Memorized } from "./Memorized";
import { Stars } from "./Stars";

/** 単語カード: 漢字, ピンイン, 日本語訳, 星, 覚えた, 例文 */
export function WordCard({
  word,
  onStars,
  onMemorized,
  onEdit,
}: {
  word: Word;
  onStars?: (n: number) => void;
  onMemorized?: (v: boolean) => void;
  onEdit?: () => void;
}) {
  return (
    <article className="pop">
      <div className="flex items-start justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <Stars value={word.stars} onChange={onStars} size="lg" />
          <Memorized value={word.memorized} onChange={onMemorized} />
        </div>
        {onEdit && (
          <button
            onClick={onEdit}
            className="inline-flex items-center gap-1.5 rounded-full border border-line px-3 py-1.5 text-sm text-muted hover:border-accent hover:text-accent"
          >
            <PencilIcon className="size-4" />
            編集
          </button>
        )}
      </div>
      <div className="mt-2 flex flex-col items-center text-center">
        <h2 className={`han ${hanSize(word.zh)} font-bold leading-tight tracking-wider`}>{word.zh}</h2>
        <Pinyin pinyin={word.pinyin} zh={word.zh} size="lg" className="mt-3" />
        {word.pos && (
          <p className="mt-2 text-sm text-muted">{word.pos}</p>
        )}
        <p className="mt-3 text-xl">{word.ja || <span className="text-muted">(訳なし)</span>}</p>
      </div>
      {word.examples.length > 0 && (
        <section className="mt-6">
          <h3 className="mb-2 text-xs font-semibold tracking-widest text-muted">例文</h3>
          <ul className="space-y-2.5">
            {word.examples.map((ex, i) => (
              <li key={i} className="rounded-2xl border border-line bg-surface2/60 px-4 py-3">
                <p className="han text-lg leading-relaxed">{ex.zh}</p>
                <Pinyin pinyin={ex.pinyin} zh={ex.zh} size="sm" className="mt-1" />
                {ex.ja && <p className="mt-1 text-sm">{ex.ja}</p>}
              </li>
            ))}
          </ul>
        </section>
      )}
    </article>
  );
}
