"""SQLite に単語帳と星, 覚えたフラグを保存する."""

import re
import secrets
import sqlite3
import string
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

from .pos import POS_COLUMN_DDL

SCHEMA = f"""
CREATE TABLE IF NOT EXISTS words (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    uid TEXT,
    zh TEXT NOT NULL,
    pinyin TEXT NOT NULL,
    ja TEXT NOT NULL,
    stars INTEGER NOT NULL DEFAULT 0 CHECK (stars BETWEEN 0 AND 3),
    memorized INTEGER NOT NULL DEFAULT 0 CHECK (memorized IN (0, 1)),
    {POS_COLUMN_DDL},
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);
CREATE TABLE IF NOT EXISTS examples (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    word_id INTEGER NOT NULL REFERENCES words(id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    zh TEXT NOT NULL,
    pinyin TEXT NOT NULL,
    ja TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS examples_word ON examples(word_id, position);
"""


UID_RE = re.compile(r"^[a-z0-9]{10}$")
CREATED_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
_UID_CHARS = string.ascii_lowercase + string.digits
_CREATED_BASE = datetime(2000, 1, 1, tzinfo=timezone.utc)


def new_uid() -> str:
    """単語の固定 ID. URL (#w/<uid>) に使う. 数値の id と違い, エクスポートとインポートで変わらない."""
    return "".join(secrets.choice(_UID_CHARS) for _ in range(10))


def valid_uid(v: Any) -> str | None:
    return v if isinstance(v, str) and UID_RE.match(v) else None


def valid_created_at(v: Any) -> str | None:
    """エクスポートと同じ UTC の秒まで (`2000-01-01T00:00:00Z`)."""
    return v if isinstance(v, str) and CREATED_RE.match(v) else None


def created_from_id(wid: int) -> str:
    """古い行に付ける登録時刻. id が小さいほど早い."""
    return (_CREATED_BASE + timedelta(seconds=max(0, int(wid)))).strftime("%Y-%m-%dT%H:%M:%SZ")


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def to_bool(v: Any) -> bool:
    """JSON の true/false のほか, TOML や手書きの 1/0, "true"/"false" も受け付ける."""
    if isinstance(v, str):
        return v.strip().lower() in ("1", "true", "yes", "on")
    return bool(v)


def _row(r: sqlite3.Row) -> dict:
    d = dict(r)
    d["memorized"] = bool(d.get("memorized", 0))
    d["pos"] = d["pos"] if d.get("pos") else None
    return d


def clamp_stars(n: Any) -> int:
    try:
        n = int(n)
    except (TypeError, ValueError):
        return 0
    return max(0, min(3, n))


class DB:
    def __init__(self, path: Path | str):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        # isolation_level=None: トランザクションは tx() と _migrate() で明示的に始める
        self._conn = sqlite3.connect(self.path, check_same_thread=False, timeout=30, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.execute("PRAGMA journal_mode = WAL")
        self._conn.executescript(SCHEMA)
        self._migrate()
        self._lock = threading.RLock()

    def _migrate(self) -> None:
        """古い DB に足りない列と索引を足す. memorized, uid, created_at, pos の列は後から増えた.

        BEGIN IMMEDIATE で書き込みの鍵を取ってから調べるので, 二つのプロセスが同時に起動しても順番に進む.
        それでも先に列が足されていた場合の duplicate column name は無視する.
        """
        c = self._conn
        c.execute("BEGIN IMMEDIATE")
        try:
            cols = {r["name"] for r in c.execute("PRAGMA table_info(words)")}
            if "memorized" not in cols:
                self._add_column("memorized INTEGER NOT NULL DEFAULT 0 CHECK (memorized IN (0, 1))")
            if "pos" not in cols:
                self._add_column(POS_COLUMN_DDL)
            if "uid" not in cols:
                self._add_column("uid TEXT")
            if "created_at" not in cols:
                # 仮の値を入れてから, すぐ id 順の時刻で置き換える
                self._add_column("created_at TEXT NOT NULL DEFAULT '2000-01-01T00:00:00Z'")
                for r in c.execute("SELECT id FROM words ORDER BY id"):
                    c.execute("UPDATE words SET created_at = ? WHERE id = ?", (created_from_id(r["id"]), r["id"]))
            else:
                for r in c.execute("SELECT id, created_at FROM words ORDER BY id"):
                    if not valid_created_at(r["created_at"]):
                        c.execute("UPDATE words SET created_at = ? WHERE id = ?", (created_from_id(r["id"]), r["id"]))
            if "updated_at" not in cols:
                # SQLite は ALTER で非定数の DEFAULT を付けられないので, 定数を入れてから今の時刻で埋める
                self._add_column("updated_at TEXT NOT NULL DEFAULT '2000-01-01T00:00:00Z'")
                c.execute("UPDATE words SET updated_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now')")
            # uid が空か形の違う行と, 同じ uid の2行目以降に新しい uid を付けてから, 一意の索引を作る
            rows = c.execute("SELECT id, uid FROM words ORDER BY id").fetchall()
            used = {r["uid"] for r in rows if r["uid"]}
            seen: set[str] = set()
            bad = []
            for r in rows:
                if valid_uid(r["uid"]) and r["uid"] not in seen:
                    seen.add(r["uid"])
                else:
                    bad.append(r)
            for r in bad:
                uid = new_uid()
                while uid in used:
                    uid = new_uid()
                used.add(uid)
                c.execute("UPDATE words SET uid = ? WHERE id = ?", (uid, r["id"]))
            c.execute("CREATE UNIQUE INDEX IF NOT EXISTS words_uid ON words(uid)")
            c.commit()
        except BaseException:
            c.rollback()
            raise

    def _add_column(self, ddl: str) -> None:
        try:
            self._conn.execute(f"ALTER TABLE words ADD COLUMN {ddl}")
        except sqlite3.OperationalError as e:
            if "duplicate column name" not in str(e):
                raise

    @contextmanager
    def tx(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                yield self._conn
                self._conn.commit()
            except BaseException:
                self._conn.rollback()
                raise

    # ---- read ----
    def count(self) -> int:
        with self._lock:
            return self._conn.execute("SELECT COUNT(*) FROM words").fetchone()[0]

    def _examples_for(self, ids: list[int]) -> dict[int, list[dict]]:
        out: dict[int, list[dict]] = {i: [] for i in ids}
        if not ids:
            return out
        rows = self._conn.execute(
            f"SELECT word_id, zh, pinyin, ja FROM examples WHERE word_id IN ({','.join('?' * len(ids))}) ORDER BY word_id, position",
            ids,
        ).fetchall()
        for r in rows:
            out[r["word_id"]].append({"zh": r["zh"], "pinyin": r["pinyin"], "ja": r["ja"]})
        return out

    def list_words(self) -> list[dict]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM words ORDER BY id").fetchall()
            ex = self._examples_for([r["id"] for r in rows])
        return [{**_row(r), "examples": ex[r["id"]]} for r in rows]

    def get_word(self, word_id: int) -> dict | None:
        with self._lock:
            r = self._conn.execute("SELECT * FROM words WHERE id = ?", (word_id,)).fetchone()
            if r is None:
                return None
            return {**_row(r), "examples": self._examples_for([word_id])[word_id]}

    def find_by_uid(self, uid: str) -> int | None:
        with self._lock:
            r = self._conn.execute("SELECT id FROM words WHERE uid = ?", (uid,)).fetchone()
        return r["id"] if r else None

    def get_by_uid(self, uid: str) -> dict | None:
        wid = self.find_by_uid(uid)
        return None if wid is None else self.get_word(wid)

    def find_same(self, zh: str, pinyin: str, pos: str | None = None) -> int | None:
        """漢字とピンイン (声調と空白を無視) と品詞が同じ単語を探す.
        同じ漢字で読みが違うもの, 品詞が違うものは別物として扱う."""
        from .pinyin import normalize

        key = normalize(pinyin)
        want = pos or None
        with self._lock:
            rows = self._conn.execute("SELECT id, pinyin, pos FROM words WHERE zh = ? ORDER BY id", (zh,)).fetchall()
        for r in rows:
            if normalize(r["pinyin"]) == key and (r["pos"] or None) == want:
                return r["id"]
        return None

    # ---- write ----
    def _set_examples(self, c: sqlite3.Connection, word_id: int, examples: list[dict]) -> None:
        c.execute("DELETE FROM examples WHERE word_id = ?", (word_id,))
        c.executemany(
            "INSERT INTO examples (word_id, position, zh, pinyin, ja) VALUES (?, ?, ?, ?, ?)",
            [(word_id, i, e["zh"], e["pinyin"], e["ja"]) for i, e in enumerate(examples)],
        )

    def insert_word(self, w: dict) -> int:
        """w["uid"] が正しい形で, まだ使われていなければそれを使う. なければ新しく作る."""
        with self.tx() as c:
            uid = valid_uid(w.get("uid"))
            if uid is None or c.execute("SELECT 1 FROM words WHERE uid = ?", (uid,)).fetchone():
                uid = new_uid()
            created = valid_created_at(w.get("created_at")) or now_utc()
            cur = c.execute(
                "INSERT INTO words (uid, zh, pinyin, ja, stars, memorized, pos, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    uid,
                    w["zh"],
                    w["pinyin"],
                    w["ja"],
                    clamp_stars(w.get("stars", 0)),
                    int(to_bool(w.get("memorized", False))),
                    w.get("pos"),
                    created,
                ),
            )
            wid = cur.lastrowid
            self._set_examples(c, wid, w.get("examples") or [])
        return wid

    def update_word(self, word_id: int, w: dict) -> bool:
        """w に含まれるキーだけ更新する. examples があれば丸ごと置き換える."""
        fields = {k: w[k] for k in ("zh", "pinyin", "ja") if k in w}
        if "stars" in w:
            fields["stars"] = clamp_stars(w["stars"])
        if "memorized" in w:
            fields["memorized"] = int(to_bool(w["memorized"]))
        if "pos" in w:
            fields["pos"] = w["pos"]  # None で未設定に戻せる
        with self.tx() as c:
            if c.execute("SELECT 1 FROM words WHERE id = ?", (word_id,)).fetchone() is None:
                return False
            if fields:
                sets = ", ".join(f"{k} = ?" for k in fields)
                c.execute(
                    f"UPDATE words SET {sets}, updated_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') WHERE id = ?",
                    [*fields.values(), word_id],
                )
            if "examples" in w and w["examples"] is not None:
                self._set_examples(c, word_id, w["examples"])
        return True

    def set_stars(self, word_id: int, stars: Any) -> int | None:
        s = clamp_stars(stars)
        with self.tx() as c:
            cur = c.execute("UPDATE words SET stars = ? WHERE id = ?", (s, word_id))
            if cur.rowcount == 0:
                return None
        return s

    def set_memorized(self, word_id: int, memorized: Any) -> bool | None:
        m = to_bool(memorized)
        with self.tx() as c:
            cur = c.execute("UPDATE words SET memorized = ? WHERE id = ?", (int(m), word_id))
            if cur.rowcount == 0:
                return None
        return m

    def delete_word(self, word_id: int) -> bool:
        with self.tx() as c:
            return c.execute("DELETE FROM words WHERE id = ?", (word_id,)).rowcount > 0

    def delete_all(self) -> None:
        with self.tx() as c:
            c.execute("DELETE FROM examples")
            c.execute("DELETE FROM words")
