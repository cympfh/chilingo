import type { Example, Word, WordInput } from "./types";

const TOKEN_KEY = "chilingo.token";

export const getToken = () => localStorage.getItem(TOKEN_KEY) ?? "";
export const setToken = (t: string) =>
  t ? localStorage.setItem(TOKEN_KEY, t) : localStorage.removeItem(TOKEN_KEY);

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

/** パスはすべて相対 (api/...). ページの URL を基準に解決するので, サブパスに置いても動く */
async function request<T>(path: string, init: RequestInit = {}, token = getToken()): Promise<T> {
  const headers = new Headers(init.headers);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (init.body && typeof init.body === "string") headers.set("Content-Type", "application/json");
  const res = await fetch(path, { ...init, headers });
  if (!res.ok) {
    let msg = `${res.status} ${res.statusText}`;
    try {
      const j = await res.json();
      if (typeof j.detail === "string") msg = j.detail;
      else if (Array.isArray(j.detail)) msg = j.detail.map((d: { msg: string }) => d.msg).join(", ");
    } catch {
      /* 本文が JSON でない */
    }
    if (res.status === 401) msg = "トークンが違うか, 設定されていません";
    throw new ApiError(res.status, msg);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export const api = {
  words: () => request<Word[]>("api/words"),
  create: (w: WordInput) => request<Word>("api/words", { method: "POST", body: JSON.stringify(w) }),
  update: (id: number, w: WordInput) =>
    request<Word>(`api/words/${id}`, { method: "PUT", body: JSON.stringify(w) }),
  remove: (id: number) => request<void>(`api/words/${id}`, { method: "DELETE" }),
  stars: (id: number, stars: number) =>
    request<{ id: number; stars: number }>(`api/words/${id}/stars`, {
      method: "PUT",
      body: JSON.stringify({ stars }),
    }),
  memorized: (id: number, memorized: boolean) =>
    request<{ id: number; memorized: boolean }>(`api/words/${id}/memorized`, {
      method: "PUT",
      body: JSON.stringify({ memorized }),
    }),
  pinyin: (text: string, sentence = false) =>
    request<{ pinyin: string }>(
      `api/pinyin?text=${encodeURIComponent(text)}&sentence=${sentence}`,
    ).then((r) => r.pinyin),
  health: () => request<{ ok: boolean; words: number; writable: boolean; ai: boolean }>("api/health"),
  checkToken: (token: string) => request<{ ok: boolean }>("api/auth", {}, token),
  aiFill: (body: { zh: string; pinyin?: string; ja?: string; examples?: { zh: string; pinyin?: string; ja: string }[]; n?: number }) =>
    request<{
      ja: string;
      pos: string | null;
      completed: { index: number; zh: string; pinyin: string; ja: string }[];
      examples: Example[];
    }>("api/ai/fill", { method: "POST", body: JSON.stringify(body) }),
  aiJa: (zh: string, sentence = false) =>
    request<{ ja: string }>("api/ai/fill", { method: "POST", body: JSON.stringify({ zh, mode: "ja", sentence }) }),
  importFile: (file: File, mode: "merge" | "replace") => {
    const fd = new FormData();
    fd.append("file", file);
    return request<{ added: number; updated: number; total: number }>(
      `api/import?mode=${mode}`,
      { method: "POST", body: fd },
    );
  },
  ttsUrl: (text: string) => `api/tts?text=${encodeURIComponent(text)}`,
};
