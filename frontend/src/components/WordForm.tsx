import { useEffect, useRef, useState, type ReactNode } from "react";
import { api } from "../api";
import { POS_VALUES } from "../pos";
import type { Word, WordInput } from "../types";
import { Modal } from "./Modal";
import { PlusIcon, SparkleIcon, TrashIcon, XIcon } from "./Icons";
import { Speaker } from "./Speaker";
import { Memorized } from "./Memorized";
import { Stars } from "./Stars";

type Ex = { zh: string; pinyin: string; ja: string };

const field =
  "w-full rounded-xl border border-line bg-bg px-3 py-2.5 outline-none placeholder:text-muted/80 focus:border-accent";

function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1 flex items-baseline justify-between text-sm font-medium">
        {label}
        {hint && <span className="text-xs font-normal text-muted">{hint}</span>}
      </span>
      {children}
    </label>
  );
}

/** 単語の登録と編集. ピンインは空なら保存時にサーバーが自動で入れる */
export function WordForm({
  word,
  onClose,
  onSaved,
  onDeleted,
}: {
  word: Word | null;
  onClose: () => void;
  onSaved: (w: Word) => void;
  onDeleted: (id: number) => void;
}) {
  const [zh, setZh] = useState(word?.zh ?? "");
  const [pinyin, setPinyin] = useState(word?.pinyin ?? "");
  const [ja, setJa] = useState(word?.ja ?? "");
  const [stars, setStars] = useState(word?.stars ?? 0);
  const [memorized, setMemorized] = useState(word?.memorized ?? false);
  const [pos, setPos] = useState(word?.pos ?? "");
  const [examples, setExamples] = useState<Ex[]>(word?.examples.map((e) => ({ ...e })) ?? []);
  const [busy, setBusy] = useState(false);
  const [aiBusy, setAiBusy] = useState(false);
  const [aiJaBusy, setAiJaBusy] = useState<"word" | number | null>(null);
  const [aiEnabled, setAiEnabled] = useState(false);
  const [error, setError] = useState("");
  // 応答が返った時点の値で上書き確認する (リクエスト開始時の値だと古い)
  const jaRef = useRef(ja);
  const examplesRef = useRef(examples);
  jaRef.current = ja;
  examplesRef.current = examples;

  useEffect(() => {
    api
      .health()
      .then((h) => setAiEnabled(!!h.ai))
      .catch(() => setAiEnabled(false));
  }, []);

  const setEx = (i: number, patch: Partial<Ex>) =>
    setExamples((xs) => xs.map((x, j) => (j === i ? { ...x, ...patch } : x)));

  const fillPinyin = async () => {
    if (!zh.trim()) return;
    try {
      setPinyin(await api.pinyin(zh.trim()));
    } catch (e) {
      setError(String((e as Error).message));
    }
  };
  const fillExPinyin = async (i: number) => {
    const t = examples[i].zh.trim();
    if (!t) return;
    try {
      setEx(i, { pinyin: await api.pinyin(t, true) });
    } catch (e) {
      setError(String((e as Error).message));
    }
  };

  const fillWithAi = async () => {
    const wordZh = zh.trim();
    if (!wordZh || aiBusy || busy) return;
    const sent = examples.map((x) => ({ zh: x.zh, pinyin: x.pinyin, ja: x.ja }));
    setAiBusy(true);
    setError("");
    try {
      const res = await api.aiFill({
        zh: wordZh,
        pinyin: pinyin.trim() || undefined,
        ja: jaRef.current.trim() || undefined,
        examples: sent.map((x) => ({
          zh: x.zh.trim(),
          pinyin: x.pinyin.trim() || undefined,
          ja: x.ja.trim(),
        })),
        n: 3,
      });
      const currentJa = jaRef.current.trim();
      if (!currentJa) {
        setJa(res.ja);
      } else if (res.ja && res.ja !== currentJa && confirm("日本語訳がすでに入っています。AI の訳で上書きしますか？")) {
        setJa(res.ja);
      }
      const filled = new Map((res.completed ?? []).map((c) => [c.index, c]));
      setExamples(() => {
        const xs = examplesRef.current;
        const base = xs.length === sent.length ? xs : sent;
        const next = base.map((x, i) => {
          const c = filled.get(i);
          if (!c) return x;
          return {
            zh: x.zh.trim() ? x.zh : c.zh,
            pinyin: x.pinyin.trim() ? x.pinyin : c.pinyin,
            ja: x.ja.trim() ? x.ja : c.ja,
          };
        });
        return [...next, ...res.examples];
      });
      // 未設定のときだけ品詞を入れる. 利用者が選んだ値は上書きしない (応答時の値で判断)
      if (res.pos && (POS_VALUES as readonly string[]).includes(res.pos)) {
        setPos((current) => current || res.pos || "");
      }
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setAiBusy(false);
    }
  };

  const fillOneJa = async (target: "word" | number) => {
    const source = target === "word" ? zh.trim() : examples[target].zh.trim();
    if (!source || aiBusy || aiJaBusy !== null || busy) return;
    setAiJaBusy(target);
    setError("");
    try {
      const res = await api.aiJa(source, target !== "word");
      if (target === "word") {
        const current = jaRef.current.trim();
        if (!current) {
          setJa(res.ja);
        } else if (res.ja && res.ja !== current && confirm("日本語訳がすでに入っています。AI の訳で上書きしますか？")) {
          setJa(res.ja);
        }
      } else {
        const current = (examplesRef.current[target]?.ja ?? "").trim();
        if (!current) {
          setEx(target, { ja: res.ja });
        } else if (res.ja && res.ja !== current && confirm("日本語訳がすでに入っています。AI の訳で上書きしますか？")) {
          setEx(target, { ja: res.ja });
        }
      }
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setAiJaBusy(null);
    }
  };

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    const body: WordInput = {
      zh: zh.trim(),
      pinyin: pinyin.trim() || undefined,
      ja: ja.trim(),
      stars,
      memorized,
      pos: pos || null,
      examples: examples
        .filter((x) => x.zh.trim())
        .map((x) => ({ zh: x.zh.trim(), pinyin: x.pinyin.trim() || undefined, ja: x.ja.trim() })),
    };
    try {
      onSaved(word ? await api.update(word.id, body) : await api.create(body));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const del = async () => {
    if (!word || !confirm(`「${word.zh}」を削除しますか`)) return;
    setBusy(true);
    try {
      await api.remove(word.id);
      onDeleted(word.id);
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  };

  return (
    <Modal title={word ? "単語を編集" : "単語を登録"} onClose={onClose} wide>
      <form onSubmit={save} className="space-y-4 pb-2">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="漢字">
            <input value={zh} onChange={(e) => setZh(e.target.value)} required autoFocus={!word} className={`${field} han text-lg`} placeholder="你好" />
          </Field>
          <Field label="日本語訳">
            <div className="flex gap-2">
              <input value={ja} onChange={(e) => setJa(e.target.value)} className={field} placeholder="こんにちは" />
              {aiEnabled && (
                <button
                  type="button"
                  onClick={() => fillOneJa("word")}
                  disabled={busy || aiBusy || aiJaBusy !== null || !zh.trim()}
                  className="shrink-0 rounded-xl border border-line px-3 text-sm hover:border-accent hover:text-accent disabled:opacity-50"
                >
                  {aiJaBusy === "word" ? "補完中…" : "AI補完"}
                </button>
              )}
            </div>
          </Field>
        </div>
        <Field label="ピンイン" hint="空なら自動で入ります">
          <div className="flex gap-2">
            <input value={pinyin} onChange={(e) => setPinyin(e.target.value)} className={field} placeholder="nǐhǎo" />
            <button type="button" onClick={fillPinyin} className="shrink-0 rounded-xl border border-line px-3 text-sm hover:border-accent hover:text-accent">
              自動
            </button>
            {zh.trim() && <Speaker text={zh.trim()} size="lg" />}
          </div>
        </Field>
        <div className="flex flex-wrap items-center gap-3">
          <span className="text-sm font-medium">星</span>
          <Stars value={stars} onChange={setStars} />
          <Memorized value={memorized} onChange={setMemorized} />
          <label className="flex items-center gap-2 text-sm font-medium">
            品詞
            <select
              value={pos}
              onChange={(e) => setPos(e.target.value)}
              className="rounded-xl border border-line bg-bg px-3 py-1.5 font-normal outline-none focus:border-accent"
            >
              <option value="">未設定</option>
              {POS_VALUES.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>
          </label>
        </div>

        {aiEnabled && (
          <button
            type="button"
            onClick={fillWithAi}
            disabled={busy || aiBusy || aiJaBusy !== null || !zh.trim()}
            className="inline-flex w-full items-center justify-center gap-1.5 rounded-2xl border border-line px-4 py-2.5 text-sm font-medium hover:border-accent hover:text-accent disabled:opacity-50 sm:w-auto"
          >
            <SparkleIcon className="size-4" />
            {aiBusy ? "補完中…" : "AI で補完"}
          </button>
        )}

        <div>
          <div className="mb-2 flex items-center justify-between">
            <span className="text-sm font-medium">例文</span>
            <button
              type="button"
              onClick={() => setExamples((xs) => [...xs, { zh: "", pinyin: "", ja: "" }])}
              className="inline-flex items-center gap-1 rounded-full border border-line px-3 py-1 text-sm hover:border-accent hover:text-accent"
            >
              <PlusIcon className="size-4" /> 追加
            </button>
          </div>
          <div className="space-y-3">
            {examples.map((x, i) => (
              <div key={i} className="relative space-y-2 rounded-2xl border border-line bg-surface2/50 p-3">
                <button
                  type="button"
                  onClick={() => setExamples((xs) => xs.filter((_, j) => j !== i))}
                  className="absolute right-2 top-2 rounded-full p-1 text-muted hover:text-accent"
                  aria-label="例文を消す"
                >
                  <XIcon className="size-4" />
                </button>
                <input value={x.zh} onChange={(e) => setEx(i, { zh: e.target.value })} className={`${field} han pr-9`} placeholder="中国語の例文" />
                <div className="flex gap-2">
                  <input value={x.pinyin} onChange={(e) => setEx(i, { pinyin: e.target.value })} className={field} placeholder="ピンイン (空なら自動)" />
                  <button type="button" onClick={() => fillExPinyin(i)} className="shrink-0 rounded-xl border border-line px-3 text-sm hover:border-accent hover:text-accent">
                    自動
                  </button>
                  {x.zh.trim() && <Speaker text={x.zh.trim()} size="lg" />}
                </div>
                <div className="flex gap-2">
                  <input value={x.ja} onChange={(e) => setEx(i, { ja: e.target.value })} className={field} placeholder="日本語訳" />
                  {aiEnabled && (
                    <button
                      type="button"
                      onClick={() => fillOneJa(i)}
                      disabled={busy || aiBusy || aiJaBusy !== null || !x.zh.trim()}
                      className="shrink-0 rounded-xl border border-line px-3 text-sm hover:border-accent hover:text-accent disabled:opacity-50"
                    >
                      {aiJaBusy === i ? "補完中…" : "AI補完"}
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>

        {error && <p className="rounded-xl bg-accent/15 px-3 py-2 text-sm text-accent">{error}</p>}

        <div className="flex gap-3 pt-1">
          {word && (
            <button type="button" onClick={del} disabled={busy || aiBusy || aiJaBusy !== null} className="inline-flex items-center gap-1.5 rounded-2xl border border-line px-4 py-3 text-accent hover:border-accent">
              <TrashIcon className="size-4" /> 削除
            </button>
          )}
          <button type="submit" disabled={busy || aiBusy || aiJaBusy !== null || !zh.trim()} className="flex-1 rounded-2xl bg-accent py-3 font-semibold text-accent-fg disabled:opacity-50">
            {busy ? "保存中…" : "保存"}
          </button>
        </div>
      </form>
    </Modal>
  );
}
