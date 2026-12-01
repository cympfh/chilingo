/** 品詞の許可リスト. 1単語につき1つ. 未設定は空. */
export const POS_VALUES = [
  "名詞",
  "動詞",
  "形容詞",
  "副詞",
  "介詞",
  "接続詞",
  "助詞",
  "量詞",
  "代詞",
  "数詞",
  "助動詞",
  "感嘆詞",
  "成句",
  "構文",
] as const;

export type Pos = (typeof POS_VALUES)[number];
