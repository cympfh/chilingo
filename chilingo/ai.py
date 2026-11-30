"""xAI (grok-4.7) を使って, 日本語訳と例文を補完する."""

from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request

from .pinyin import has_han, to_pinyin

log = logging.getLogger("chilingo")

XAI_URL = "https://api.x.ai/v1/chat/completions"
MODEL = "grok-4.7"
REASONING_EFFORT = "medium"
TIMEOUT_SEC = 90.0

# ピンインはこちらで付けるので, モデルには漢字と日本語訳だけ返させる
RESPONSE_FORMAT = {
    "type": "json_schema",
    "json_schema": {
        "name": "word_fill",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {
                "ja": {"type": "string", "description": "単語の日本語訳"},
                "examples": {
                    "type": "array",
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
            "required": ["ja", "examples"],
            "additionalProperties": False,
        },
    },
}

SYSTEM = """あなたは中国語を学ぶ日本語話者のための辞書アシスタントです.
与えられた中国語の単語について, 自然で簡潔な日本語訳と, その単語を使った例文を作ってください.
例文は学習者がすぐ使える短い日常の文にし, 難しい語彙は避けます.
単語が簡体字なら例文も簡体字, 繁体字なら繁体字に揃えます.
すでに例文がある場合は, それらと内容が重ならない別の例文を作ってください.
日本語訳がすでに与えられている場合はそれを尊重しつつ, より自然な訳があれば提案してください.
ピンインは出力しないでください."""


class AiError(Exception):
    """xAI の呼び出しや応答に失敗した. メッセージはユーザーに出してよい."""


def complete(api_key: str, messages: list[dict], timeout: float = TIMEOUT_SEC) -> str:
    """Chat Completions を呼び, アシスタントの本文を返す. 失敗時は AiError."""
    body = json.dumps(
        {
            "model": MODEL,
            "reasoning_effort": REASONING_EFFORT,
            "messages": messages,
            "response_format": RESPONSE_FORMAT,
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
        err_body = e.read().decode("utf-8", errors="replace") if e.fp else ""
        log.warning("xAI が %s を返しました: %s", e.code, err_body[:300])
        raise AiError("AI を呼び出せませんでした") from e
    except urllib.error.URLError as e:
        log.warning("xAI に接続できませんでした: %s", e.reason)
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


def _user_message(zh: str, pinyin: str, ja: str, examples: list[dict], n: int) -> str:
    lines = [f"単語 (漢字): {zh}", f"例文の数: {n}"]
    if pinyin:
        lines.append(f"ピンイン: {pinyin}")
    if ja:
        lines.append(f"今の日本語訳: {ja}")
    if examples:
        lines.append("すでに入っている例文:")
        for ex in examples:
            ezh = (ex.get("zh") or "").strip()
            eja = (ex.get("ja") or "").strip()
            if ezh:
                lines.append(f"- {ezh}" + (f" / {eja}" if eja else ""))
    return "\n".join(lines)


def fill(
    *,
    api_key: str,
    zh: str,
    pinyin: str = "",
    ja: str = "",
    examples: list[dict] | None = None,
    n: int = 3,
) -> dict:
    """日本語訳と例文を作る. 例文のピンインは pypinyin で付け直す."""
    zh = zh.strip()
    if not zh:
        raise AiError("漢字を渡してください")
    n = max(1, min(int(n), 8))
    existing = examples or []
    content = complete(
        api_key,
        [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": _user_message(zh, pinyin.strip(), ja.strip(), existing, n)},
        ],
    )
    data = _parse_content(content)
    ja_out = str(data.get("ja") or "").strip()
    if not ja_out:
        raise AiError("AI が日本語訳を返せませんでした")

    out: list[dict] = []
    for ex in data.get("examples") or []:
        if not isinstance(ex, dict):
            continue
        ezh = str(ex.get("zh") or "").strip()
        eja = str(ex.get("ja") or "").strip()
        if not ezh or not has_han(ezh):
            continue
        out.append({"zh": ezh, "pinyin": to_pinyin(ezh, sentence=True), "ja": eja})
        if len(out) >= n:
            break
    if not out:
        raise AiError("AI が例文を返せませんでした")
    return {"ja": ja_out, "examples": out}
