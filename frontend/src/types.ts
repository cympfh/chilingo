export type Example = { zh: string; pinyin: string; ja: string };

export type Word = {
  id: number;
  zh: string;
  pinyin: string;
  ja: string;
  stars: number;
  examples: Example[];
  created_at?: string;
  updated_at?: string;
};

export type WordInput = {
  zh: string;
  pinyin?: string;
  ja: string;
  stars?: number;
  examples: { zh: string; pinyin?: string; ja: string }[];
};
