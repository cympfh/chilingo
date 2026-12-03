"""xAI (grok-4.7) を使って, 日本語訳と例文, 品詞を補完する."""

from __future__ import annotations

import http.client
import json
import logging
import urllib.error
import urllib.request

from .pinyin import has_han, to_pinyin
from .pos import POS_VALUES, PosError, parse_pos

log = logging.getLogger("chilingo")

XAI_URL = "https://api.x.ai/v1/chat/completions"
MODEL = "grok-4.7"
REASONING_EFFORT = "medium"
TIMEOUT_SEC = 90.0

# 保存時の上限に合わせる (例文の日本語訳は 1000 まで)
WORD_JA_MAX = 500
EX_ZH_MAX = 500
EX_JA_MAX = 1000
EX_PY_MAX = 1000

SYSTEM = """あなたは中国語を学ぶ日本語話者のための辞書アシスタントです.
与えられた中国語の単語について, 自然で簡潔な日本語訳と, その単語を使った例文を作ってください.
例文は学習者がすぐ使える短い日常の文にし, 難しい語彙は避けます.
単語が簡体字なら例文も簡体字, 繁体字なら繁体字に揃えます.
completed には, すでに入っている例文のうち欠けている欄だけを, 指定された index で埋めてください.
中国語だけの例文には日本語訳を, 日本語訳だけの例文には中国語を書いてください.
すでに入っている欄は変えず, そのまま返してください.
examples には, すでに入っている例文と重ならない新しい例文を指定の数だけ書いてください.
ピンインは出力しないでください.
品詞 (pos) は次のどれか1つです: 名詞, 動詞, 形容詞, 副詞, 介詞, 接続詞, 助詞, 量詞, 代詞, 数詞, 助動詞, 感嘆詞, 成句, 構文.
1単語につき品詞は1つです. 同じ漢字でも品詞が違えば別の単語として扱います.
構文は「虽然…却…」「因为…所以…」「~得多」「越…越…」のような型に使います."""


class AiError(Exception):
    """xAI の呼び出しや応答に失敗した. メッセージはユーザーに出してよい."""


def _clip(text: str, limit: int) -> str:
    text = text.strip()
    return text if len(text) <= limit else text[:limit]


def _pos_out(data: dict) -> str | None:
    """許可リストにない品詞は捨てる."""
    try:
        return parse_pos(data.get("pos"))
    except PosError:
        return None


def _response_format(n_new: int, n_complete: int) -> dict:
    """structured JSON のスキーマ. 新しい例文の個数と, 補完する既存例文の個数に合わせる."""
    return {
        "type": "json_schema",
        "json_schema": {
            "name": "word_fill",
            "strict": True,
            "schema": {
                "type": "object",
                "properties": {
                    "ja": {"type": "string", "description": "単語の日本語訳"},
                    "pos": {
                        "type": "string",
                        "enum": list(POS_VALUES),
                        "description": "単語の品詞. 許可リストから1つ.",
                    },
                    "completed": {
                        "type": "array",
                        "minItems": 0,
                        "maxItems": max(n_complete, 0),
                        "items": {
                            "type": "object",
                            "properties": {
                                "index": {"type": "integer", "minimum": 0, "description": "入力した examples の添字"},
                                "zh": {"type": "string", "description": "中国語の例文 (漢字)"},
                                "ja": {"type": "string", "description": "例文の日本語訳"},
                            },
                            "required": ["index", "zh", "ja"],
                            "additionalProperties": False,
                        },
                    },
                    "examples": {
                        "type": "array",
                        "minItems": n_new,
                        "maxItems": n_new,
                        "items": {
                            "type": "object",
                            "properties": {
                                "zh": {"type": "string", "description": "中国語の例文 (漢字)"},
                                "ja": {"type": "string", "description": "例文の日本語訳"},
                            },
                            "required": ["zh", "ja"],
                            "additionalProperties": False,
                        },
                    },
                },
                "required": ["ja", "pos", "completed", "examples"],
                "additionalProperties": False,
            },
        },
    }


def complete(
    api_key: str,
    messages: list[dict],
    timeout: float = TIMEOUT_SEC,
    response_format: dict | None = None,
) -> str:
    """Chat Completions を呼び, アシスタントの本文を返す. 失敗時は AiError."""
    body = json.dumps(
        {
            "model": MODEL,
            "reasoning_effort": REASONING_EFFORT,
            "messages": messages,
            "response_format": response_format or _response_format(3, 0),
        }
    ).encode()
    req = urllib.request.Request(
        XAI_URL,
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 (URL は定数)
            raw = r.read()
    except TimeoutError as e:
        raise AiError("AI への接続がタイムアウトしました") from e
    except urllib.error.HTTPError as e:
        if e.fp:
            e.read()  # 読み捨てる. 本文はログに出さない
        log.warning("xAI が %s を返しました", e.code)
        raise AiError("AI を呼び出せませんでした") from e
    except (http.client.HTTPException, OSError) as e:
        log.warning("xAI に接続できませんでした: %s", type(e).__name__)
        raise AiError("AI に接続できませんでした") from e

    try:
        data = json.loads(raw.decode())
        content = data["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as e:
        log.warning("xAI の応答の形が違います")
        raise AiError("AI の応答を解析できませんでした") from e
    if not isinstance(content, str) or not content.strip():
        raise AiError("AI の応答が空でした")
    return content


def _parse_content(content: str) -> dict:
    text = content.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[-1]
        if text.endswith("```"):
            text = text[: text.rfind("```")]
        text = text.strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise AiError("AI の応答を解析できませんでした") from e
    if not isinstance(data, dict):
        raise AiError("AI の応答を解析できませんでした")
    return data


def _example_line(i: int, zh: str, ja: str) -> str:
    z = zh or "(なし)"
    j = ja or "(なし)"
    missing = []
    if zh and not ja:
        missing.append("日本語訳")
    if ja and not zh:
        missing.append("中国語")
    hint = f"  ← {', '.join(missing)}を補完" if missing else ""
    return f"- [{i}] 中国語: {z} / 日本語訳: {j}{hint}"


def _user_message(zh: str, pinyin: str, ja: str, examples: list[dict], n: int) -> str:
    lines = [f"単語 (漢字): {zh}", f"新しい例文の数: {n}"]
    if pinyin:
        lines.append(f"ピンイン: {pinyin}")
    if ja:
        lines.append(f"今の日本語訳: {ja}")
    if examples:
        lines.append("すでに入っている例文 (欠けている欄だけ completed で補完し, 入っている欄は変えないでください):")
        for i, ex in enumerate(examples):
            ezh = (ex.get("zh") or "").strip()
            eja = (ex.get("ja") or "").strip()
            if ezh or eja:
                lines.append(_example_line(i, ezh, eja))
    else:
        lines.append("既存の例文はありません.")
    lines.append(f"examples に, 上と重ならない新しい例文を {n} 個書いてください.")
    lines.append("pos に, この単語の品詞を許可リストから1つ書いてください.")
    return "\n".join(lines)


def _finished_example(zh: str, ja: str, pinyin: str = "") -> dict | None:
    zh = _clip(zh, EX_ZH_MAX)
    ja = _clip(ja, EX_JA_MAX)
    if not zh or not has_han(zh):
        return None
    py = _clip(pinyin, EX_PY_MAX) if pinyin.strip() else to_pinyin(zh, sentence=True)
    return {"zh": zh, "pinyin": _clip(py, EX_PY_MAX), "ja": ja}


def fill(
    *,
    api_key: str,
    zh: str,
    pinyin: str = "",
    ja: str = "",
    examples: list[dict] | None = None,
    n: int = 3,
) -> dict:
    """日本語訳と例文, 品詞を補完する.

    既存例文の空欄 (中国語だけ / 日本語訳だけ / ピンインだけ) を埋め, 入っている欄は上書きしない.
    そのあと新しい例文を n 個付ける. 例文のピンインは pypinyin で付ける.
    品詞は許可リストの1つ. リストにない値は捨てて null にする.
    戻りは {ja, pos, completed:[{index, zh, pinyin, ja}], examples:[...]}.
    """
    zh = zh.strip()
    if not zh:
        raise AiError("漢字を渡してください")
    n = max(1, min(int(n), 8))
    existing = examples or []
    rows = []
    for ex in existing:
        if not isinstance(ex, dict):
            rows.append({"zh": "", "ja": "", "pinyin": ""})
            continue
        rows.append(
            {
                "zh": str(ex.get("zh") or "").strip(),
                "ja": str(ex.get("ja") or "").strip(),
                "pinyin": str(ex.get("pinyin") or "").strip(),
            }
        )

    need_text = [i for i, r in enumerate(rows) if (r["zh"] and not r["ja"]) or (r["ja"] and not r["zh"])]
    content = complete(
        api_key,
        [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": _user_message(zh, pinyin.strip(), ja.strip(), rows, n)},
        ],
        response_format=_response_format(n, len(need_text)),
    )
    data = _parse_content(content)
    ja_out = _clip(str(data.get("ja") or ""), WORD_JA_MAX)
    if not ja_out:
        raise AiError("AI が日本語訳を返せませんでした")

    # モデルが返した補完を, 空欄だけに適用する
    merged = [dict(r) for r in rows]
    for item in data.get("completed") or []:
        if not isinstance(item, dict):
            continue
        try:
            idx = int(item.get("index"))
        except (TypeError, ValueError):
            continue
        if idx < 0 or idx >= len(merged):
            continue
        row = merged[idx]
        mzh = str(item.get("zh") or "").strip()
        mja = str(item.get("ja") or "").strip()
        if not row["zh"] and mzh and has_han(mzh):
            row["zh"] = _clip(mzh, EX_ZH_MAX)
        if not row["ja"] and mja:
            row["ja"] = _clip(mja, EX_JA_MAX)

    # ピンインが空で漢字がある例文は, こちらで付ける (モデルは使わない)
    completed: list[dict] = []
    for i, (before, after) in enumerate(zip(rows, merged, strict=True)):
        if after["zh"] and not after["pinyin"]:
            after["pinyin"] = to_pinyin(after["zh"], sentence=True)
        changed = after != before
        finished = after["zh"] and after["ja"] and has_han(after["zh"])
        if changed and finished:
            ex = _finished_example(after["zh"], after["ja"], after["pinyin"])
            if ex:
                completed.append({"index": i, **ex})

    known_zh = {r["zh"] for r in merged if r["zh"]}
    new: list[dict] = []
    for ex in data.get("examples") or []:
        if not isinstance(ex, dict):
            continue
        ezh = str(ex.get("zh") or "").strip()
        eja = str(ex.get("ja") or "").strip()
        if ezh in known_zh:
            continue
        item = _finished_example(ezh, eja)
        if item is None:
            continue
        new.append(item)
        known_zh.add(item["zh"])
        if len(new) >= n:
            break

    if not new and not completed:
        raise AiError("AI が例文を返せませんでした")
    return {"ja": ja_out, "pos": _pos_out(data), "completed": completed, "examples": new}

JA_SYSTEM = """あなたは中国語を学ぶ日本語話者のための辞書アシスタントです.
与えられた中国語の単語または例文の, 自然で簡潔な日本語訳だけを返してください.
説明, ピンイン, 別名の列挙は書かないでください."""


def _ja_format() -> dict:
    return {
        "type": "json_schema",
        "json_schema": {
            "name": "ja_only",
            "strict": True,
            "schema": {
                "type": "object",
                "properties": {"ja": {"type": "string", "description": "日本語訳"}},
                "required": ["ja"],
                "additionalProperties": False,
            },
        },
    }


def fill_ja(*, api_key: str, zh: str, sentence: bool = False) -> dict:
    """漢字 (単語または例文) の日本語訳だけを返す. 戻りは {ja}."""
    zh = zh.strip()
    if not zh:
        raise AiError("漢字を渡してください")
    kind = "例文" if sentence else "単語"
    content = complete(
        api_key,
        [
            {"role": "system", "content": JA_SYSTEM},
            {"role": "user", "content": f"次の中国語の{kind}の日本語訳: {zh}"},
        ],
        response_format=_ja_format(),
    )
    data = _parse_content(content)
    limit = EX_JA_MAX if sentence else WORD_JA_MAX
    ja_out = _clip(str(data.get("ja") or ""), limit)
    if not ja_out:
        raise AiError("AI が日本語訳を返せませんでした")
    return {"ja": ja_out}
