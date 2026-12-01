"""単語帳のエクスポートとインポート.

エクスポートは JSON. インポートは v2 の JSON と, v1 の TOML (``[[items]]`` に zh/pinyin/ja) を受け付ける.
"""

import json
import tomllib
from typing import Any

from .db import DB, clamp_stars, to_bool, valid_created_at, valid_uid
from .pinyin import to_pinyin
from .pos import PosError, parse_pos

FORMAT = "chilingo/v2"


class DataError(ValueError):
    pass


def export_data(db: DB) -> dict:
    words = [
        {
            "uid": w["uid"],
            "zh": w["zh"],
            "pinyin": w["pinyin"],
            "ja": w["ja"],
            "stars": w["stars"],
            "memorized": w["memorized"],
            "pos": w["pos"],
            "created_at": w["created_at"],
            "examples": w["examples"],
        }
        for w in db.list_words()
    ]
    return {"format": FORMAT, "count": len(words), "words": words}


def parse(raw: bytes | str) -> list[dict]:
    """JSON (v2) か TOML (v1/v2) を読んで, 単語の dict の list にする."""
    text = raw.decode("utf-8-sig") if isinstance(raw, bytes) else raw
    stripped = text.lstrip()
    data: Any
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        if stripped.startswith("{"):
            raise DataError(f"JSON を読めません: {e}") from e
        try:
            data = tomllib.loads(text)
        except tomllib.TOMLDecodeError as e2:
            raise DataError(f"JSON としても TOML としても読めません: {e2}") from e2
    if isinstance(data, list):
        items = data
    elif isinstance(data, dict):
        items = data.get("words", data.get("items"))
    else:
        items = None
    if not isinstance(items, list):
        raise DataError("words (JSON) か items (TOML) の配列が見つかりません")
    return [normalize_word(it, i) for i, it in enumerate(items)]


def _s(v: Any) -> str:
    return v.strip() if isinstance(v, str) else ""


def normalize_example(e: Any) -> dict:
    if not isinstance(e, dict):
        raise DataError("例文は zh/pinyin/ja を持つオブジェクトにしてください")
    zh = _s(e.get("zh"))
    if not zh:
        raise DataError("例文の zh が空です")
    return {"zh": zh, "pinyin": _s(e.get("pinyin")) or to_pinyin(zh, sentence=True), "ja": _s(e.get("ja"))}


def normalize_word(it: Any, index: int = 0) -> dict:
    """入力を検証して整える. pinyin が空なら自動で入れる."""
    if not isinstance(it, dict):
        raise DataError(f"{index + 1} 件目がオブジェクトではありません")
    zh = _s(it.get("zh"))
    if not zh:
        raise DataError(f"{index + 1} 件目の zh が空です")
    out: dict = {
        "zh": zh,
        "pinyin": _s(it.get("pinyin")) or to_pinyin(zh),
        "ja": _s(it.get("ja")),
        "examples": [normalize_example(e) for e in (it.get("examples") or [])],
    }
    if "stars" in it:
        out["stars"] = clamp_stars(it["stars"])
    if valid_uid(it.get("uid")):
        out["uid"] = it["uid"]
    if "memorized" in it:
        out["memorized"] = to_bool(it["memorized"])
    if "pos" in it:
        try:
            out["pos"] = parse_pos(it["pos"])
        except PosError as e:
            raise DataError(f"{index + 1} 件目の{e}") from e
    if valid_created_at(it.get("created_at")):
        out["created_at"] = it["created_at"]
    return out


def import_words(db: DB, words: list[dict], mode: str = "merge") -> dict:
    """mode=merge: uid が同じ単語を上書きする. uid で見つからなければ, 漢字とピンインと品詞が同じ単語を上書きする.
    どちらもなければ追加する. 上書きでは DB の uid と created_at を変えない.
    uid と漢字+ピンイン+品詞が別の単語を指すときは uid を優先する (漢字+ピンインが同じでも品詞が違えば別の単語になる).
    ファイルの中で同じ uid が2回目以降に出てきたら, replace と同じく新しい uid で追加し, 1つ目を上書きしない.
    mode=replace: 全部消してから入れる. ファイルの uid はそのまま使う."""
    if mode not in ("merge", "replace"):
        raise DataError("mode は merge か replace です")
    added = updated = 0
    if mode == "replace":
        db.delete_all()
    seen: set[str] = set()
    for w in words:
        wid = None
        if w.get("uid") in seen:
            w = {k: v for k, v in w.items() if k != "uid"}  # 2回目以降は新しい uid で追加する
            db.insert_word(w)
            added += 1
            continue
        if w.get("uid"):
            seen.add(w["uid"])
        if mode == "merge":
            wid = (db.find_by_uid(w["uid"]) if w.get("uid") else None) or db.find_same(w["zh"], w["pinyin"], w.get("pos"))
        if wid is None:
            db.insert_word(w)
            added += 1
        else:
            patch = dict(w)
            patch.pop("uid", None)  # 既存の単語の uid は変えない
            patch.pop("created_at", None)  # 登録時刻も変えない
            if not patch.get("examples"):
                patch.pop("examples", None)  # 例文のないファイルで既存の例文を消さない
            db.update_word(wid, patch)
            updated += 1
    return {"added": added, "updated": updated, "total": db.count()}
