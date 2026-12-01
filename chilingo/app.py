"""FastAPI アプリ. /api 以下が API で, それ以外はビルド済みのフロントエンドを返す."""

import logging
import secrets
import urllib.request
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, Field

from . import ai, transfer
from .config import Settings, load_settings
from .db import DB
from .pinyin import has_han, normalize, to_pinyin
from .pos import PosError, parse_pos
from .tts import synthesize

log = logging.getLogger("chilingo")


class ExampleIn(BaseModel):
    zh: str = Field(min_length=1, max_length=500)
    pinyin: str | None = Field(default=None, max_length=1000)
    ja: str = Field(default="", max_length=1000)


class WordIn(BaseModel):
    zh: str = Field(min_length=1, max_length=100)
    pinyin: str | None = Field(default=None, max_length=300)
    ja: str = Field(default="", max_length=500)
    stars: int | None = None
    memorized: bool | None = None
    pos: str | None = None
    examples: list[ExampleIn] = Field(default_factory=list, max_length=50)


class AiExampleIn(BaseModel):
    """AI 補完用. 欠けた欄を埋めるので, 漢字か日本語訳が空でも受け取る."""
    zh: str = Field(default="", max_length=500)
    pinyin: str | None = Field(default=None, max_length=1000)
    ja: str = Field(default="", max_length=1000)


class AiFillIn(BaseModel):
    zh: str = Field(min_length=1, max_length=500)
    pinyin: str | None = Field(default=None, max_length=300)
    ja: str | None = Field(default=None, max_length=500)
    examples: list[AiExampleIn] = Field(default_factory=list, max_length=50)
    n: int = Field(default=3, ge=1, le=8)
    mode: Literal["fill", "ja"] = "fill"
    sentence: bool = False


class StarsIn(BaseModel):
    stars: int


class MemorizedIn(BaseModel):
    memorized: bool


def seed_from_url(db: DB, url: str) -> dict:
    with urllib.request.urlopen(url, timeout=30) as r:  # noqa: S310 (URL は設定値)
        raw = r.read()
    return transfer.import_words(db, transfer.parse(raw), mode="merge")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    db = DB(settings.db_path)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if not settings.token:
            log.warning("CHILINGO_TOKEN が未設定なので, 書き込み API はすべて 401 になります")
        if db.count() == 0 and settings.seed_url:
            try:
                res = await run_in_threadpool(seed_from_url, db, settings.seed_url)
                log.warning("空の DB に v1 の単語帳を取り込みました: %s", res)
            except Exception as e:  # 取り込みに失敗しても起動は続ける
                log.warning("v1 の単語帳を取り込めませんでした: %s", e)
        yield

    app = FastAPI(title="ChiLingo", version="2.0.0", lifespan=lifespan)
    app.state.db = db
    app.state.settings = settings

    def require_token(request: Request) -> None:
        auth = request.headers.get("authorization", "")
        given = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
        if not settings.token or not given or not secrets.compare_digest(given, settings.token):
            raise HTTPException(401, "トークンが違います", headers={"WWW-Authenticate": "Bearer"})

    auth = [Depends(require_token)]

    def word_or_404(word_id: int) -> dict:
        w = db.get_word(word_id)
        if w is None:
            raise HTTPException(404, "単語がありません")
        return w

    def clean(body: WordIn) -> dict:
        data = body.model_dump(exclude_none=True)
        # pos を省くと今の値を残す. null や空文字を送ると未設定に戻す
        if "pos" in body.model_fields_set:
            data["pos"] = body.pos
        try:
            return transfer.normalize_word(data)
        except transfer.DataError as e:
            raise HTTPException(422, str(e)) from e

    @app.get("/api/health")
    def health():
        return {
            "ok": True,
            "words": db.count(),
            "writable": bool(settings.token),
            "ai": bool(settings.xai_api_key),
        }

    @app.get("/api/auth")
    def auth_check(_: None = Depends(require_token)):
        return {"ok": True}

    @app.get("/api/words")
    def list_words(
        q: str = "",
        min_stars: int = Query(0, ge=0, le=3),
        sort: Literal["id", "stars", "created", "old", "new"] = "id",
        memorized: bool | None = None,
        pos: str | None = None,
    ):
        words = [w for w in db.list_words() if w["stars"] >= min_stars]
        if memorized is not None:
            words = [w for w in words if w["memorized"] == memorized]
        if pos is not None and pos != "":
            if pos == "none":
                words = [w for w in words if not w.get("pos")]
            else:
                try:
                    want = parse_pos(pos)
                except PosError as e:
                    raise HTTPException(422, str(e)) from e
                words = [w for w in words if w.get("pos") == want]
        if q.strip():
            nq = normalize(q)
            nq_py = "".join(c for c in nq if not c.isdigit())
            words = [
                w
                for w in words
                if nq in normalize(w["zh"])
                or nq in normalize(w["ja"])
                or (nq_py and nq_py in "".join(c for c in normalize(w["pinyin"]) if not c.isdigit()))
                or any(nq in normalize(e["zh"]) or nq in normalize(e["ja"]) for e in w["examples"])
            ]
        if sort == "stars":
            words.sort(key=lambda w: (-w["stars"], w["id"]))
        elif sort == "old":
            # 古い順. 同じ秒なら id が小さい方を先にする
            words.sort(key=lambda w: (w.get("created_at") or "", w["id"]))
        elif sort in ("new", "created"):
            # 新しい順. created は互換のための別名. 同じ秒なら id が大きい方を先にする
            words.sort(key=lambda w: (w.get("created_at") or "", w["id"]), reverse=True)
        return words

    @app.get("/api/words/{word_id}")
    def get_word(word_id: int):
        return word_or_404(word_id)

    @app.get("/api/words/uid/{uid}")
    def get_word_by_uid(uid: str):
        w = db.get_by_uid(uid)
        if w is None:
            raise HTTPException(404, "単語がありません")
        return w

    @app.post("/api/words", status_code=201, dependencies=auth)
    def create_word(body: WordIn):
        return db.get_word(db.insert_word(clean(body)))

    @app.put("/api/words/{word_id}", dependencies=auth)
    def update_word(word_id: int, body: WordIn):
        w = clean(body)
        w.setdefault("examples", [])
        if not db.update_word(word_id, w):
            raise HTTPException(404, "単語がありません")
        return db.get_word(word_id)

    @app.delete("/api/words/{word_id}", status_code=204, dependencies=auth)
    def delete_word(word_id: int):
        if not db.delete_word(word_id):
            raise HTTPException(404, "単語がありません")

    @app.put("/api/words/{word_id}/stars", dependencies=auth)
    def set_stars(word_id: int, body: StarsIn):
        s = db.set_stars(word_id, body.stars)
        if s is None:
            raise HTTPException(404, "単語がありません")
        return {"id": word_id, "stars": s}

    @app.put("/api/words/{word_id}/memorized", dependencies=auth)
    def set_memorized(word_id: int, body: MemorizedIn):
        m = db.set_memorized(word_id, body.memorized)
        if m is None:
            raise HTTPException(404, "単語がありません")
        return {"id": word_id, "memorized": m}

    @app.post("/api/ai/fill", dependencies=auth)
    def ai_fill(body: AiFillIn):
        if not settings.xai_api_key:
            raise HTTPException(503, "AI 補完は使えません (XAI_API_KEY が未設定です)")
        zh = body.zh.strip()
        if not zh:
            raise HTTPException(422, "漢字を入力してください")
        try:
            if body.mode == "ja":
                return ai.fill_ja(api_key=settings.xai_api_key, zh=zh, sentence=body.sentence)
            return ai.fill(
                api_key=settings.xai_api_key,
                zh=zh,
                pinyin=(body.pinyin or "").strip(),
                ja=(body.ja or "").strip(),
                examples=[e.model_dump() for e in body.examples],
                n=body.n,
            )
        except ai.AiError as e:
            raise HTTPException(502, str(e)) from e

    @app.get("/api/pinyin")
    def pinyin(text: str = Query(..., max_length=500), sentence: bool = False):
        return {"text": text, "pinyin": to_pinyin(text, sentence=sentence)}

    @app.get("/api/tts")
    async def tts(text: str = Query(..., min_length=1, max_length=200)):
        text = text.strip()
        if not has_han(text):
            raise HTTPException(422, "漢字を含むテキストを渡してください")
        try:
            path = await run_in_threadpool(synthesize, settings.audio_dir, text)
        except Exception as e:
            log.warning("音声を作れませんでした: %s", e)
            raise HTTPException(502, "音声を作れませんでした") from e
        return FileResponse(path, media_type="audio/mpeg", headers={"Cache-Control": "public, max-age=31536000, immutable"})

    @app.get("/api/export")
    def export():
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
        return JSONResponse(
            transfer.export_data(db),
            headers={"Content-Disposition": f'attachment; filename="chilingo-{stamp}.json"'},
        )

    @app.post("/api/import", dependencies=auth)
    async def import_(
        file: UploadFile = File(...),
        mode: Literal["merge", "replace"] = "merge",
    ):
        raw = await file.read()
        try:
            words = transfer.parse(raw)
            return transfer.import_words(db, words, mode=mode)
        except transfer.DataError as e:
            raise HTTPException(422, str(e)) from e

    # ---- フロントエンド (SPA) ----
    static = settings.static_dir

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str, request: Request):
        segments = path.split("/")
        # 存在しない API と静的ファイルは 404 にする. index.html を返すと, ブラウザが HTML を JS として読んで画面が真っ白になる
        if "api" in segments or "assets" in segments[:-1] or "." in segments[-1]:
            target = (static / path).resolve()
            if "api" not in segments and target.is_file() and static.resolve() in target.parents:
                return static_file(path, target)
            raise HTTPException(404)
        if not (static / "index.html").exists():
            return JSONResponse({"detail": "フロントエンドがビルドされていません (frontend/ で npm run build)"}, status_code=404)
        if path == "":
            return FileResponse(static / "index.html", headers={"Cache-Control": "no-cache"})
        # 画面はハッシュ (#test) だけで切り替えるので, それ以外のパスはアプリの根元へ戻す.
        # 相対パスで返すので, /chilingo/ のような接頭辞を外して転送するプロキシの下でも根元に戻る.
        # foo -> ./, foo/bar -> ../, foo/bar/ -> ../../
        # 深さはブラウザが見ている URL で数える. path は %2F を / に戻してあるので, 生のパスを使う
        depth = raw_path(request).count("/")
        return RedirectResponse("../" * depth or "./", status_code=302)

    def raw_path(request: Request) -> str:
        """アプリの根元から見た, % を戻す前のパス (先頭の / を1つだけ除く).

        //foo のように / が続くときに全部除くと, ブラウザの深さより浅く数えてしまい, 同じ URL へのリダイレクトが続く.
        """
        raw = request.scope.get("raw_path") or request.url.path.encode()
        p = raw.decode("latin-1").split("?", 1)[0]
        root = request.scope.get("root_path", "")
        if root and p.startswith(root):
            p = p[len(root):]
        return p[1:] if p.startswith("/") else p

    def static_file(path: str, target: Path) -> FileResponse:
        cache = "public, max-age=31536000, immutable" if path.startswith("assets/") else "no-cache"
        return FileResponse(target, headers={"Cache-Control": cache})

    return app

