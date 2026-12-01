export type Example = { zh: string; pinyin: string; ja: string };

export type Word = {
  id: number;
  uid: string;
  zh: string;
  pinyin: string;
  ja: string;
  stars: number;
  memorized: boolean;
  pos: string | null;
  examples: Example[];
  created_at?: string;
  updated_at?: string;
};

export type WordInput = {
  zh: string;
  pinyin?: string;
  ja: string;
  stars?: number;
  memorized?: boolean;
  pos?: string | null;
  examples: { zh: string; pinyin?: string; ja: string }[];
};
