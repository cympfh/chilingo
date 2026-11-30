import { useRef, useState } from "react";
import { api, getToken, setToken } from "../api";
import { Modal } from "./Modal";

export function Settings({
  onClose,
  onTokenChange,
  onImported,
  count,
}: {
  onClose: () => void;
  onTokenChange: (t: string) => void;
  onImported: (msg: string) => void;
  count: number;
}) {
  const [token, setTok] = useState(getToken());
  const [status, setStatus] = useState<{ ok: boolean; msg: string } | null>(null);
  const [mode, setMode] = useState<"merge" | "replace">("merge");
  const [busy, setBusy] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  const saveToken = async () => {
    const t = token.trim();
    if (!t) {
      setToken("");
      onTokenChange("");
      setStatus({ ok: true, msg: "トークンを消しました" });
      return;
    }
    try {
      await api.checkToken(t);
      setToken(t);
      onTokenChange(t);
      setStatus({ ok: true, msg: "トークンを確認しました. 登録と編集ができます" });
    } catch (e) {
      setStatus({ ok: false, msg: (e as Error).message });
    }
  };

  const doImport = async () => {
    const f = fileRef.current?.files?.[0];
    if (!f) return;
    if (mode === "replace" && !confirm("今の単語帳を全部消してから読み込みます. よろしいですか")) return;
    setBusy(true);
    try {
      const r = await api.importFile(f, mode);
      onImported(`読み込みました: 追加 ${r.added}, 更新 ${r.updated}, 合計 ${r.total} 語`);
      if (fileRef.current) fileRef.current.value = "";
    } catch (e) {
      setStatus({ ok: false, msg: (e as Error).message });
    } finally {
      setBusy(false);
    }
  };

  const section = "rounded-2xl border border-line bg-surface2/40 p-4";
  const btn = "rounded-xl border border-line px-4 py-2.5 text-sm font-medium hover:border-accent hover:text-accent";

  return (
    <Modal title="設定" onClose={onClose}>
      <div className="space-y-4 pb-2">
        <section className={section}>
          <h3 className="font-semibold">トークン</h3>
          <p className="mt-1 text-sm text-muted">書き込み用のトークンです. 登録, 編集, 削除, 星の変更, インポートに使います. トークンだけをこのブラウザに保存します (単語はサーバーに保存されます).</p>
          <div className="mt-3 flex gap-2">
            <input
              type="password"
              value={token}
              onChange={(e) => setTok(e.target.value)}
              placeholder="CHILINGO_TOKEN"
              autoComplete="current-password"
              className="w-full rounded-xl border border-line bg-bg px-3 py-2.5 outline-none focus:border-accent"
            />
            <button onClick={saveToken} className="shrink-0 rounded-xl bg-fg px-4 font-semibold text-bg">
              保存
            </button>
          </div>
          {status && <p className={`mt-2 text-sm ${status.ok ? "text-fg" : "text-accent"}`}>{status.msg}</p>}
        </section>

        <section className={section}>
          <h3 className="font-semibold">エクスポート</h3>
          <p className="mt-1 text-sm text-muted">単語帳 {count} 語を, 星と例文ごと JSON に書き出します.</p>
          <a href="api/export" download className={`${btn} mt-3 inline-block`}>
            JSON をダウンロード
          </a>
        </section>

        <section className={section}>
          <h3 className="font-semibold">インポート</h3>
          <p className="mt-1 text-sm text-muted">エクスポートした JSON か, v1 の TOML (<code>[[items]]</code>) を読み込みます.</p>
          <input ref={fileRef} type="file" accept=".json,.toml,application/json,text/plain" className="mt-3 block w-full text-sm file:mr-3 file:rounded-xl file:border-0 file:bg-fg file:px-4 file:py-2 file:font-semibold file:text-bg" />
          <div className="mt-3 space-y-1.5 text-sm">
            <label className="flex items-center gap-2">
              <input type="radio" checked={mode === "merge"} onChange={() => setMode("merge")} className="accent-[var(--c-accent)]" />
              追加と上書き (同じ漢字の単語は上書き)
            </label>
            <label className="flex items-center gap-2">
              <input type="radio" checked={mode === "replace"} onChange={() => setMode("replace")} className="accent-[var(--c-accent)]" />
              全部入れ替え
            </label>
          </div>
          <button onClick={doImport} disabled={busy} className={`${btn} mt-3`}>
            {busy ? "読み込み中…" : "読み込む"}
          </button>
        </section>
      </div>
    </Modal>
  );
}
