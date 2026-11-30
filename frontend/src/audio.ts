/** 共用の Audio 要素. スマホの自動再生制限を避けるため, タップの中で unlock し, 以降も同じ要素を使う. */

const SILENCE =
  "data:audio/wav;base64,UklGRigAAABXQVZFZm10IBIAAAABAAEARKwAAIhYAQACABAAAABkYXRhAgAAAAEA";

let audio: HTMLAudioElement | null = null;
let session = 0;
const userPlayListeners = new Set<() => void>();

function ensureAudio(): HTMLAudioElement {
  if (!audio) {
    audio = new Audio();
    audio.preload = "auto";
  }
  return audio;
}

/** ユーザーのタップの中で呼ぶ. 無音を再生して, 同じ要素での後続の play を許可する. */
export function unlockAudio(): void {
  const a = ensureAudio();
  a.src = SILENCE;
  void a.play().then(() => {
    a.pause();
    a.currentTime = 0;
  }).catch(() => {
    /* 拒否されても, 続く play は同じジェスチャー内なら通ることがある */
  });
}

/** 今の再生を止める. 待ち中の playUrl / sleep は "stopped" で終わる. */
export function stopAudio(): void {
  session += 1;
  if (!audio) return;
  audio.onended = null;
  audio.onerror = null;
  audio.pause();
}

export function playUrl(url: string, hooks?: { onPlaying?: () => void }): Promise<"ended" | "stopped"> {
  const a = ensureAudio();
  const my = ++session;
  return new Promise((resolve) => {
    const finish = (r: "ended" | "stopped") => {
      if (my !== session) {
        resolve("stopped");
        return;
      }
      a.onended = null;
      a.onerror = null;
      a.onplaying = null;
      resolve(r);
    };
    a.onended = () => finish("ended");
    // 壊れた音声は飛ばして次へ進める
    a.onerror = () => finish("ended");
    a.onplaying = () => {
      if (my === session) hooks?.onPlaying?.();
    };
    a.src = url;
    a.play().catch(() => finish("stopped"));
  });
}

export function sleep(ms: number): Promise<"ended" | "stopped"> {
  const my = session;
  return new Promise((resolve) => {
    window.setTimeout(() => resolve(my === session ? "ended" : "stopped"), ms);
  });
}

/** スピーカーボタンなど, ユーザーが別の音声を再生し始めたとき. */
export function subscribeUserPlay(cb: () => void): () => void {
  userPlayListeners.add(cb);
  return () => userPlayListeners.delete(cb);
}

export function beginUserPlayback(): void {
  for (const cb of [...userPlayListeners]) cb();
}
