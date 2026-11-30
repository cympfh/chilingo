# CLAUDE.md

Guidance for coding agents working in this repository.

## Project

ChiLingo v2: a Chinese vocabulary app. FastAPI + SQLite backend (`chilingo/`), React + Vite + TypeScript + Tailwind v4 frontend (`frontend/`). One Docker container serves `/api/*` and the built SPA on port 8094. User-facing docs are in README.md (Japanese).

## Commands

```bash
uv sync                      # Python deps (incl. dev group: pytest, httpx)
uv run pytest -q             # backend tests
make dev-api                 # uvicorn --factory chilingo.app:create_app --reload --port 8094
make dev-web                 # Vite dev server, proxies /api to 8094
cd frontend && npm run build # type-check + build to frontend/dist
docker build -t chilingo .   # multi-stage: node build -> python runtime
```

## Architecture

- `chilingo/app.py` `create_app(settings)` builds the app; tests pass a `Settings` with a tmp data dir and `seed_url=""`.
- Data: SQLite at `$CHILINGO_DATA_DIR/chilingo.db`, tables `words` (zh, pinyin, ja, stars 0..3, memorized 0/1 returned as bool, uid = stable random id, `created_at` / `updated_at` as UTC `YYYY-MM-DDTHH:MM:SSZ`) and `examples` (word_id, position, zh, pinyin, ja). `DB._migrate()` adds columns missing from older DBs (`memorized`, `uid`, `created_at`); add new columns the same way. Missing or invalid `created_at` values are filled in id order (2000-01-01T00:00:00Z + id seconds). No localStorage for word data; the browser only stores the token and UI prefs (sort, filters).
- Auth: single bearer token `CHILINGO_TOKEN`. Reads are public; writes (create/update/delete/stars/memorized/import) and `POST /api/ai/fill` require it. Unset token = read-only.
- Pinyin: `pypinyin` tone marks; words joined (`nǐhǎo`), examples space-separated. Auto-filled when omitted. Search normalizes away tones, spaces, digits and maps ü/v to u (`chilingo/pinyin.py`, mirrored in `frontend/src/search.ts`).
- Audio: `/api/tts?text=` -> gTTS zh-cn, cached as `$CHILINGO_DATA_DIR/audio/<md5>.mp3`.
- AI fill: optional env `XAI_API_KEY`. When set, `GET /api/health` includes `"ai": true` and the register/edit form shows「AI で補完」. `POST /api/ai/fill` `{zh, pinyin?, ja?, examples?, n=3}` calls xAI Chat Completions (`https://api.x.ai/v1/chat/completions`, model `grok-4.7`, `reasoning_effort: "medium"`, structured JSON with `minItems`/`maxItems` on the new-example array). Returns `{ja, completed:[{index,zh,pinyin,ja}], examples:[{zh,pinyin,ja}]}`. `completed` fills blanks in the submitted examples by index (zh-only → ja, ja-only → zh, empty pinyin → pypinyin) and never overwrites non-empty user fields. `examples` is always `n` new sentences to append (default 3), even if some already exist. Example pinyin is always generated with pypinyin (`sentence=True`). Output strings are clipped to save limits (word ja 500, example zh 500, example ja 1000). Missing key -> 503; xAI errors/timeouts/`OSError`/`http.client.HTTPException` -> 502 (log status code only, not the error body). The UI fills empty word `ja` (confirms overwrite using the value at completion time, not the stale pre-request value), merges `completed` into existing rows, and appends new examples for the user to edit before save. `mode=ja` (optional `sentence=true` for an example) returns only `{ja}` for that one zh string; the form shows a small「AI補完」button to the right of the word's and each example's Japanese field, which calls this mode and changes only that field (confirm before overwrite; disabled when source zh is empty; hidden when health `ai` is false). Tests mock `chilingo.ai.complete`, plus a urlopen stub that checks the request body shape.
- `uid`: stable per-word id (10 chars, `[a-z0-9]`), generated on insert and by `_migrate()` for old rows, exported, and reused on import (replace keeps file uids; merge matches by uid first, then (zh, pinyin), and never overwrites an existing uid; if uid points to word A while (zh, pinyin) matches word B, uid wins; a uid repeated within one file is dropped for the later rows, which are inserted with fresh uids). The DB connection uses `isolation_level=None` with explicit `BEGIN IMMEDIATE` in `tx()` and `_migrate()`. Numeric `id` is not stable across replace-import, so links use `#w/<uid>`.
- Stars and the memorized flag are independent. `GET /api/words` filters with `min_stars` and `memorized=true|false`, and sorts with `sort=id|stars|old|new` (`old` = oldest `created_at` first, then lower id; `new` = newest first, then higher id). `sort=created` is an alias for `new`; `sort=id` (the default) keeps numeric id order. The browse UI has 古い順 / 新しい順 / random / by stars (client-side on the full list; 古い順 and 新しい順 use `created_at`, and saved prefs `order`/`created` map to `old`/`new`). The test pool in the UI combines "star range" with "not memorized only". The test deck is rebuilt only when the filters or the set of word ids change, not when a flag changes mid-round.
- Import/export: `chilingo/transfer.py`. Fields absent from an import file (stars, memorized, examples) keep their DB values on merge. `created_at` is exported and reused on insert (replace, or a new word on merge). Merge updates do not change an existing row's `created_at`. Export JSON `{"format": "chilingo/v2", "words": [...]}`. Import accepts that JSON or v1 TOML `[[items]]`. Merge key is (zh, normalized pinyin) because v1 has the same hanzi with different readings.
- First run: if the DB is empty, `$CHILINGO_SEED_URL` (defaults to the v1 Dropbox TOML) is imported. Manual: `python -m chilingo.migrate [URL|FILE] [--replace]`.

## UI rules

- The app must work both at `/` and under a reverse-proxy subpath (prod: `https://s.cympfh.cc/chilingo/`). Vite `base: "./"`, and every API/audio/export URL is relative (`api/...`, never `/api/...`). Routing is hash-only (`#test`, `#w/<uid>` opens that word card; `App.tsx` keeps the hash in sync with the open card: opening a card pushes `#w/<uid>`, prev/next replaces it, closing calls `history.back()` if we pushed (else replaces with `#`), and a deep link is rewritten to `#` + pushed `#w/<uid>` so Back closes the card; state follows `popstate`); do not add path-based routes. The SPA catch-all in `chilingo/app.py` returns 404 for missing `api/`, `assets/` (any depth) and file-like paths, and 302-redirects other unknown paths to the app root with a relative `Location` (`./`, `../`, ...).

- Every place that shows pinyin (word and examples) has a speaker button to its right (`<Pinyin>` in `frontend/src/components/Speaker.tsx`). TTS playback uses a single shared `Audio` element (`frontend/src/audio.ts`). Browse-mode 「自動連続再生」 unlocks that element on the user's tap, walks the currently displayed list (search / filters / sort / random) in order, opens each card, plays the word then each example via `api/tts`, pauses briefly, then advances; it stops on pause/stop, close, user prev/next/swipe/keys, a speaker tap, opening edit, or the end of the list (no loop). During autoplay, `#w/<uid>` is updated with `replaceState` so history is not flooded. A headless check lives in `tests/check_autoplay.mjs` (stripped-prefix `/chilingo/` proxy, short mocked audio).
- Theme colors are CSS variables in `frontend/src/index.css` with light and dark values. Keep muted text readable on the dark background.
