"""品詞の許可リスト. 1単語につき1つ. 未設定は None."""

from typing import Any

# 画面に出す順
POS_VALUES = (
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
)

POS_SET = frozenset(POS_VALUES)

# SQL の CHECK に使う
POS_SQL_IN = ", ".join("'" + p + "'" for p in POS_VALUES)
POS_COLUMN_DDL = f"pos TEXT CHECK (pos IS NULL OR pos IN ({POS_SQL_IN}))"


class PosError(ValueError):
    pass


def parse_pos(v: Any) -> str | None:
    """空や None は未設定. 許可リスト以外は PosError."""
    if v is None:
        return None
    if not isinstance(v, str):
        raise PosError("品詞が正しくありません")
    s = v.strip()
    if not s:
        return None
    if s not in POS_SET:
        raise PosError(f"品詞が正しくありません: {s}")
    return s
