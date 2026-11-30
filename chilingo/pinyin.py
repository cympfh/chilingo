"""ピンインの自動生成と、声調を外した検索用の正規化."""

import re
import unicodedata

from pypinyin import Style, lazy_pinyin

_HAN = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")


def to_pinyin(text: str, *, sentence: bool = False) -> str:
    """漢字を声調記号付きのピンインにする.

    単語は音節をつなげて書く (例: 你好 -> nǐhǎo).
    例文は音節をスペースで区切る (例: 你好。 -> nǐ hǎo.).
    """
    text = text.strip()
    if not text:
        return ""
    if not sentence:
        return "".join(lazy_pinyin(text, style=Style.TONE)).strip()
    parts: list[str] = []
    for ch_or_chunk in lazy_pinyin(text, style=Style.TONE, errors=lambda s: [s]):
        parts.append(ch_or_chunk)
    out = " ".join(p.strip() for p in parts if p.strip())
    # 句読点の前の空白を詰め, 全角句読点を半角にする
    out = out.translate(str.maketrans({"，": ",", "。": ".", "？": "?", "！": "!", "：": ":", "；": ";"}))
    out = re.sub(r"\s+([,.?!:;])", r"\1", out)
    return out


def has_han(text: str) -> bool:
    return bool(_HAN.search(text))


def normalize(text: str) -> str:
    """検索用に正規化する. 声調記号と空白を外し, 小文字にする. ü は v でも u でも当たるよう u にする."""
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = text.replace("v", "u")
    return re.sub(r"[\s'·]+", "", text)
