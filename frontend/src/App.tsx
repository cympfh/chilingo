import { useCallback, useEffect, useRef, useState } from "react";
import { api, getToken } from "./api";
import { stopAudio } from "./audio";
import type { Word } from "./types";
import { BrowseView } from "./components/BrowseView";
import { GearIcon, PlusIcon } from "./components/Icons";
import { Segmented } from "./components/Segmented";
import { Settings } from "./components/Settings";
import { TestView } from "./components/TestView";
import { Viewer, type Autoplay } from "./components/Viewer";
import { WordForm } from "./components/WordForm";

type Mode = "browse" | "test";

/** URL のハッシュ: #test はテストモード, #w/<uid> はその単語のカード. それ以外は眺めるモード */
function parseHash(): { mode: Mode; uid?: string } {
  const h = location.hash;
  if (h === "#test") return { mode: "test" };
  const m = h.match(/^#w\/([a-z0-9]{10})$/);
  return m ? { mode: "browse", uid: m[1] } : { mode: "browse" };
}

export default function App() {
  const [words, setWords] = useState<Word[] | null>(null);
  const [loadError, setLoadError] = useState("");
  const [token, setTokenState] = useState(getToken());
  const [mode, setMode] = useState<Mode>(() => parseHash().mode);
  // 単語を読み込んだら開く単語 (#w/<uid>). 開くまではハッシュを書き換えない
  const [pendingUid, setPendingUid] = useState<string | undefined>(() => parseHash().uid);
  const [viewer, setViewer] = useState<{ ids: number[]; index: number } | null>(null);
  const [autoplay, setAutoplay] = useState<Autoplay>(false);
  const [editing, setEditing] = useState<Word | "new" | null>(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [toast, setToast] = useState("");

  const reload = useCallback(() => {
    api
      .words()
      .then((ws) => {
        setWords(ws);
        setLoadError("");
      })
      .catch((e) => setLoadError((e as Error).message));
  }, []);

  useEffect(reload, [reload]);
  // 履歴の扱い: カードを開くときは #w/<uid> を pushState で積む. スマホの「戻る」でカードだけが閉じ,
  // アプリからは出ない. カードの中で前後に動くときは replaceState で書き換え, 履歴を増やさない.
  // pushed は「今のカードの履歴を自分で積んだか」. 積んだなら, 閉じるときは history.back() で戻す
  const pushed = useRef(false);
  const wordsRef = useRef(words);
  wordsRef.current = words;
  const viewerUid = viewer ? words?.find((w) => w.id === viewer.ids[viewer.index])?.uid : undefined;

  const openViewer = (ids: number[], index: number) => {
    const uid = words?.find((w) => w.id === ids[index])?.uid;
    setViewer({ ids, index });
    if (uid) {
      history.pushState(null, "", `#w/${uid}`);
      pushed.current = true;
    }
  };

  const stopAutoplay = useCallback(() => {
    stopAudio();
    setAutoplay(false);
  }, []);

  const pauseAutoplay = useCallback(() => {
    stopAudio();
    setAutoplay("paused");
  }, []);

  const closeViewer = () => {
    stopAutoplay();
    if (pushed.current) {
      pushed.current = false;
      history.back(); // popstate でカードを閉じる
    } else {
      setViewer(null);
      history.replaceState(null, "", mode === "test" ? "#test" : "#");
    }
  };

  const startAutoplay = (ids: number[], index: number) => {
    if (viewer) setViewer({ ids, index });
    else openViewer(ids, index);
    setAutoplay("playing");
  };

  // リンク (#w/<uid>) から開いたとき: 単語を読み込んでから開く.
  // 一つ前に # を置いてから積むので, 「戻る」でカードが閉じて一覧に残る
  useEffect(() => {
    if (!pendingUid || !words) return;
    const index = words.findIndex((w) => w.uid === pendingUid);
    if (index >= 0) {
      setViewer({ ids: words.map((w) => w.id), index });
      history.replaceState(null, "", "#");
      history.pushState(null, "", `#w/${pendingUid}`);
      pushed.current = true;
    } else {
      setToast("リンクの単語が見つかりません");
      history.replaceState(null, "", "#");
    }
    setPendingUid(undefined);
  }, [pendingUid, words]);

  // カードの中で前後に動いたときや, 単語を消して隣に移ったときは, 今の履歴を書き換える
  useEffect(() => {
    if (viewerUid && location.hash !== `#w/${viewerUid}`) history.replaceState(null, "", `#w/${viewerUid}`);
  }, [viewerUid]);

  // モードを切り替えたとき (カードは開いていない)
  useEffect(() => {
    if (pendingUid || viewer) return;
    const hash = mode === "test" ? "#test" : "#";
    if (location.hash !== hash && !(hash === "#" && location.hash === "")) history.replaceState(null, "", hash);
  }, [mode]); // eslint-disable-line react-hooks/exhaustive-deps

  // 「戻る」「進む」と, アドレス欄でハッシュを書き換えたとき. ハッシュの変化は popstate で拾える
  useEffect(() => {
    const onPop = () => {
      const h = parseHash();
      setMode(h.mode);
      if (h.uid) {
        // 「進む」で戻ってきたカードは自分で積んだものとして扱わない. 閉じるときは書き換える
        pushed.current = false;
        setPendingUid(undefined);
        const ws = wordsRef.current;
        const index = ws?.findIndex((w) => w.uid === h.uid) ?? -1;
        if (ws && index >= 0) setViewer({ ids: ws.map((w) => w.id), index });
      } else {
        pushed.current = false;
        setViewer(null);
        stopAudio();
        setAutoplay(false);
      }
    };
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);
  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(""), 3200);
    return () => clearTimeout(t);
  }, [toast]);

  const needToken = () => {
    setToast("トークンを設定すると変更できます");
    setSettingsOpen(true);
  };

  const onStars = async (w: Word, n: number) => {
    if (!token) return needToken();
    setWords((ws) => ws?.map((x) => (x.id === w.id ? { ...x, stars: n } : x)) ?? ws);
    try {
      await api.stars(w.id, n);
    } catch (e) {
      setWords((ws) => ws?.map((x) => (x.id === w.id ? { ...x, stars: w.stars } : x)) ?? ws);
      setToast((e as Error).message);
    }
  };

  const onMemorized = async (w: Word, v: boolean) => {
    if (!token) return needToken();
    setWords((ws) => ws?.map((x) => (x.id === w.id ? { ...x, memorized: v } : x)) ?? ws);
    try {
      await api.memorized(w.id, v);
    } catch (e) {
      setWords((ws) => ws?.map((x) => (x.id === w.id ? { ...x, memorized: w.memorized } : x)) ?? ws);
      setToast((e as Error).message);
    }
  };

  const onEdit = (w: Word | "new") => (token ? setEditing(w) : needToken());

  return (
    <div className="min-h-dvh">
      <header className="sticky top-0 z-30 border-b border-line/70 bg-bg/80 backdrop-blur-xl">
        <div className="mx-auto flex h-14 max-w-6xl items-center gap-3 px-4 sm:h-16">
          <a href="#" className="flex items-center gap-2" onClick={() => setMode("browse")}>
            <span className="han grid size-8 place-items-center rounded-xl bg-accent text-lg font-bold text-accent-fg shadow-lg shadow-accent/30">中</span>
            <span className="hidden text-lg font-bold tracking-tight sm:inline">ChiLingo</span>
          </a>
          <div className="mx-auto">
            <Segmented
              value={mode}
              onChange={setMode}
              options={[
                { value: "browse", label: "眺める" },
                { value: "test", label: "テスト" },
              ]}
            />
          </div>
          <button
            onClick={() => onEdit("new")}
            className="inline-flex items-center gap-1 rounded-full bg-accent px-3 py-2 text-sm font-semibold text-accent-fg active:scale-95"
            aria-label="単語を登録"
          >
            <PlusIcon className="size-4" />
            <span className="hidden sm:inline">登録</span>
          </button>
          <button onClick={() => setSettingsOpen(true)} className="relative rounded-full p-2 text-muted hover:bg-surface2 hover:text-fg" aria-label="設定">
            <GearIcon />
            {!token && <span className="absolute right-1.5 top-1.5 size-2 rounded-full bg-star" />}
          </button>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 pb-10">
        {loadError ? (
          <div className="py-20 text-center">
            <p className="text-accent">読み込めませんでした: {loadError}</p>
            <button onClick={reload} className="mt-4 rounded-xl border border-line px-4 py-2">
              再読み込み
            </button>
          </div>
        ) : words === null ? (
          <p className="py-20 text-center text-muted">読み込み中…</p>
        ) : words.length === 0 ? (
          <div className="py-20 text-center">
            <p className="text-lg">単語がまだありません</p>
            <p className="mt-2 text-muted">右上の「登録」か, 設定のインポートから追加してください</p>
          </div>
        ) : mode === "browse" ? (
          <BrowseView words={words} onOpen={openViewer} onAutoplay={startAutoplay} onStars={onStars} onMemorized={onMemorized} />
        ) : (
          <TestView words={words} onStars={onStars} onMemorized={onMemorized} canWrite={!!token} onEdit={onEdit} />
        )}
      </main>

      {viewer && words && (
        <Viewer
          words={words}
          ids={viewer.ids}
          index={viewer.index}
          setIndex={(index) => setViewer({ ...viewer, index })}
          autoplay={autoplay}
          onClose={closeViewer}
          onStopAutoplay={stopAutoplay}
          onPauseAutoplay={pauseAutoplay}
          onResumeAutoplay={() => setAutoplay("playing")}
          onStartAutoplay={() => setAutoplay("playing")}
          onStars={onStars}
          onMemorized={onMemorized}
          onEdit={(w) => {
            stopAutoplay();
            onEdit(w);
          }}
        />
      )}
      {editing && (
        <WordForm
          word={editing === "new" ? null : editing}
          onClose={() => setEditing(null)}
          onSaved={(w) => {
            setWords((ws) => (ws?.some((x) => x.id === w.id) ? ws.map((x) => (x.id === w.id ? w : x)) : [...(ws ?? []), w]));
            setEditing(null);
            setToast(editing === "new" ? `「${w.zh}」を登録しました` : "保存しました");
          }}
          onDeleted={(id) => {
            setWords((ws) => ws?.filter((x) => x.id !== id) ?? ws);
            if (viewer) {
              const ids = viewer.ids.filter((x) => x !== id);
              if (ids.length) setViewer({ ids, index: Math.min(viewer.index, ids.length - 1) });
              else closeViewer();
            }
            setEditing(null);
            setToast("削除しました");
          }}
        />
      )}
      {settingsOpen && (
        <Settings
          count={words?.length ?? 0}
          onClose={() => setSettingsOpen(false)}
          onTokenChange={setTokenState}
          onImported={(msg) => {
            setToast(msg);
            reload();
          }}
        />
      )}
      {toast && (
        <div className="pop fixed inset-x-0 bottom-6 z-50 mx-auto w-fit max-w-[90vw] rounded-full bg-fg px-5 py-2.5 text-sm font-medium text-bg shadow-2xl">
          {toast}
        </div>
      )}
    </div>
  );
}
