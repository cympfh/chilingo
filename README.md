# ChiLingo

中国語の単語帳。v2 は FastAPI と React で作り直した。単語、品詞、星、覚えたフラグはサーバーの SQLite に保存するので、どの端末から開いても同じ内容が見える。スマホでもパソコンでも使える。

## できること

- 眺めるモードでは、単語を古い順、新しい順、ランダム順、星の多い順に並べて見る。古い順と新しい順は登録時刻 (`created_at`) で並べ、同じ時刻なら古い順は id が小さい方、新しい順は大きい方を先にする。検索は漢字、ピンイン、日本語訳、例文に当たる。ピンインは声調なし（`nihao`）、数字の声調（`ni3hao3`）、`ü` の代わりの `v`（`lvse`）でも当たる。星の数と、覚えたかどうか（全部、まだ、覚えた）と、品詞（すべて、未設定、または許可された品詞）で絞り込める。
- 単語をタップすると単語カードが開く。左右のボタン、矢印キー、スワイプで前後の単語に移る。眺めるモードの「自動連続再生」を押すと、今表示している単語（検索、絞り込み、並び順のあと）をその順に開き、単語の音声と例文の音声を順に再生してから次のカードへ進む。一時停止と停止ができ、カードを閉じたり、自分で前後に動かしたり、最後の単語まで行くと止まる。連続再生中の URL は `#w/<uid>` に置き換わるが、履歴は増やさない。
- 単語カードを開いている間、URL は `#w/<uid>` になる。`uid` は単語ごとの固定の ID で、エクスポートとインポートをしても変わらない。カード上の「リンク」を押すと、この URL をコピーできる。スマホの「戻る」やブラウザの戻るボタンを押すと、カードが閉じて一覧に戻る。リンクから開いた場合も同じである。
- テストモードでは、漢字、ピンイン、音声、日本語訳のどれか1つを出題する。「確認」を押すと単語カードが出る。出題の範囲（すべて、星1以上、星2以上、星3）と出題形式を選べる。「まだのものだけ」を押すと、覚えた単語を出題しない。星の範囲と組み合わせられる。
- テストで単語カードを出したあと、下の「覚えた」か「まだ」を押すと、覚えたフラグを付け外しして次の単語へ進む。トークンを設定していないブラウザでは、代わりに「次へ」が出る。
- 単語カードには漢字、ピンイン、品詞、日本語訳、星、覚えたフラグと、0個以上の例文が載る。例文は中国語、ピンイン、日本語訳の組である。
- ピンインの右には必ずスピーカーのボタンがあり、押すと発音を再生する。音声は gTTS（`zh-cn`）でサーバーが作り、ディスクにキャッシュする。
- 覚えたい単語には星を0〜3個付ける。今と同じ数の星を押すと1つ減る。
- 星とは別に、単語ごとに覚えたフラグがある。一覧と単語カードの「まだ」「覚えた」のボタンを押すと切り替わる。
- 単語には品詞を1つ付けられる（未設定でもよい）。使える値は 名詞、動詞、形容詞、副詞、介詞、接続詞、助詞、量詞、代詞、数詞、助動詞、感嘆詞、成句、構文である。構文は「虽然…却…」や「~得多」のような型である。同じ漢字でも品詞が違えば別の単語として扱う。登録・編集画面で選べ、一覧と単語カードに表示する。
- 単語の登録、編集、削除は Web 画面と API の両方からできる。ピンインを空にして保存すると、pypinyin が声調記号付きで自動で入れる。例文のピンインも同じである。
- サーバーに `XAI_API_KEY` があるときは、登録・編集画面に「AI で補完」ボタンが出る。押すと、単語の日本語訳と、すでに書いてある例文の欠けている欄を埋める。中国語だけある例文には日本語訳を、日本語訳だけある例文には中国語を入れ、ピンインが空なら pypinyin で付ける。すでに入っている欄は上書きしない。単語の日本語訳がすでに入っている場合だけ、上書きするか確認する。そのあと、新しい例文を3つ（API では `n`、1〜8、既定は 3）末尾に追加する。すでに例文がいくつあっても追加する。品詞がまだ未設定なら、許可リストから1つ選んで入れる。利用者がすでに選んだ品詞は上書きしない。保存する前に直したり消したりできる。キーがないときは、今までどおり手で入力する。
- 単語の日本語訳と、各例文の日本語訳の右には「AI補完」ボタンもある。押すとその欄の日本語訳だけを入れる。ほかの欄（ピンイン、漢字、ほかの例文）は変えない。漢字（例文なら中国語）が空のときは押せない。すでに訳が入っているときは、上書きするか確認する。
- 単語帳を JSON にエクスポートし、インポートで戻せる。インポートは v1 の TOML も読む。

閲覧は誰でもできる。登録、編集、削除、星と覚えたフラグの変更、インポート、AI 補完には、環境変数 `CHILINGO_TOKEN` に設定したトークンが要る。Web 画面では右上の歯車からトークンを一度入れると、トークンだけがそのブラウザに保存される（単語はサーバーに保存される）。

## 構成

```
chilingo/          FastAPI のアプリ
  app.py           API と, ビルド済みフロントエンドの配信
  db.py            SQLite (words, examples)
  pinyin.py        ピンインの自動生成と検索用の正規化
  transfer.py      エクスポートとインポート (JSON, v1 TOML)
  tts.py           gTTS の音声とキャッシュ
  ai.py            xAI (grok-4.7) で日本語訳と例文を補完する
  migrate.py       v1 のデータを取り込むコマンド
frontend/          React + Vite + TypeScript + Tailwind CSS
tests/             pytest
```

本番では1つのコンテナが API（`/api/...`）とフロントエンド（それ以外のパス）の両方を返す。

## デプロイ

Docker で動かし、ポート 8094 で待ち受ける。v1 と同じポートである。

```bash
docker build -t chilingo:latest .
docker run -d --name chilingo --restart unless-stopped \
  -p 8094:8094 \
  -e CHILINGO_TOKEN='長いランダムな文字列' \
  -e XAI_API_KEY='xai-...' \
  -v chilingo-data:/data \
  chilingo:latest
```

`make docker CHILINGO_TOKEN=...` でも同じことができる。

DB（`/data/chilingo.db`）と音声のキャッシュ（`/data/audio/`）は `/data` に置く。`/data` をボリュームにしないと、コンテナを作り直したときに単語、星、覚えたフラグが消える。名前付きボリュームではなくホストのディレクトリをマウントする場合は、コンテナの中の uid 1000 が書き込めるようにしておく。

### サブパスに置く場合

画面は、JS、CSS、API をすべてページの URL からの相対パスで読む。そのため、リバースプロキシで `https://s.cympfh.cc/chilingo/` のようなサブパスに置いても、同じビルドのまま動く。プロキシは接頭辞を外してコンテナの `/` に転送すればよく、`sub_filter` でパスを書き換える必要はない。nginx なら次のように書く。

```nginx
location = /chilingo { return 301 /chilingo/; }
location /chilingo/ { proxy_pass http://127.0.0.1:8094/; }
```

末尾の `/` がない `/chilingo` を開くと、相対パスが `/assets/...` や `/api/...` に解決されて読み込みに失敗する。上の1行目のように、末尾に `/` を付けた URL へリダイレクトしてください。

v1 が使っていた `chilingo-audio` ボリュームは v2 では使わないので、v2 が動いたら消してよい。

### 環境変数

| 変数 | 既定値 | 説明 |
|---|---|---|
| `CHILINGO_TOKEN` | なし | 書き込みに使う Bearer トークン。未設定だと書き込みの API はすべて 401 になり、閲覧だけできる |
| `XAI_API_KEY` | なし | あると、単語の登録・編集で「AI で補完」が使える。xAI の API キー。未設定でもアプリは動く |
| `CHILINGO_DATA_DIR` | `./data`（Docker では `/data`） | DB と音声キャッシュを置くディレクトリ |
| `CHILINGO_SEED_URL` | v1 の Dropbox の URL | 起動時に DB が空なら、この URL の単語帳を取り込む。空文字にすると取り込まない |
| `CHILINGO_STATIC_DIR` | `./frontend/dist`（Docker では `/app/static`） | ビルド済みフロントエンドの場所 |

### v1 からの移行

DB が空の状態で起動すると、v1 の Dropbox にある `chilingo.toml` を自動で取り込む。取り込みに失敗しても起動は続き、ログに警告が出る。

手で取り込むときは次のコマンドを使う。漢字とピンインが同じ単語は上書きし、ない単語は追加する。

```bash
docker exec chilingo python -m chilingo.migrate                      # v1 の Dropbox から
docker exec chilingo python -m chilingo.migrate /data/backup.json    # ファイルから
docker exec chilingo python -m chilingo.migrate --replace FILE       # 全部消してから
```

v1 の単語帳には、同じ「你好」が閩南語と広東語の読みで2件ある。漢字が同じでもピンインが違えば別の単語として扱うので、2件とも残る。ピンインが同じでも品詞が違えば別の単語である。

## API

書き込みには `Authorization: Bearer $CHILINGO_TOKEN` を付ける。

| メソッド | パス | 認証 | 内容 |
|---|---|---|---|
| GET | `/api/health` | | 単語数と, 書き込みが有効か, AI 補完が使えるか (`ai`) |
| GET | `/api/auth` | 要 | トークンが正しいか確かめる |
| GET | `/api/words?q=&min_stars=&memorized=&pos=&sort=id\|stars\|old\|new` | | 単語の一覧（例文つき）。`memorized=true` で覚えた単語だけ、`false` でまだの単語だけを返す。`pos` に品詞（名詞、動詞 など）を指定するとその品詞だけ、`pos=none` で未設定だけを返す。`sort=old` は登録が古い順、`sort=new` は新しい順（`created_at`、同じなら id）。`sort=created` は `new` の別名。既定の `id` は数値 id 順 |
| GET | `/api/words/{id}` | | 単語1件 |
| GET | `/api/words/uid/{uid}` | | 固定の ID で単語1件 |
| POST | `/api/words` | 要 | 単語を登録する |
| PUT | `/api/words/{id}` | 要 | 単語を丸ごと置き換える（例文も）。`stars` と `memorized` と `pos` を省くと今の値を残す。`pos` に `null` または空文字を送ると未設定に戻す |
| DELETE | `/api/words/{id}` | 要 | 単語を削除する |
| PUT | `/api/words/{id}/stars` | 要 | 星を変える。`{"stars": n}`、n は 0〜3 に丸める |
| PUT | `/api/words/{id}/memorized` | 要 | 覚えたフラグを変える。`{"memorized": true}` |
| POST | `/api/ai/fill` | 要 | 日本語訳と例文を AI で提案する。`mode=ja` なら日本語訳だけ。`XAI_API_KEY` がないと 503。失敗時は 502 |
| GET | `/api/pinyin?text=&sentence=` | | ピンインを作る |
| GET | `/api/tts?text=` | | 発音の mp3（漢字を含む 200 字まで） |
| GET | `/api/export` | | 単語帳を JSON でダウンロードする |
| POST | `/api/import?mode=merge\|replace` | 要 | `file` に JSON か TOML を付けて送る |

単語を登録する例を示す。`pinyin` を省くと自動で入る。

```bash
curl -X POST http://localhost:8094/api/words \
  -H "Authorization: Bearer $CHILINGO_TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"zh": "蛋糕", "ja": "ケーキ", "pos": "名詞", "stars": 1,
       "examples": [{"zh": "我想吃蛋糕。", "ja": "ケーキが食べたい"}]}'
```

AI 補完は `POST /api/ai/fill` に漢字を渡す。任意で今のピンイン、日本語訳、例文と、追加したい新しい例文の数 `n`（1〜8、既定は 3）も送れる。戻りは `{ja, pos, completed, examples}`。`pos` は許可された品詞の1つで、リストにない値は `null` になる。`completed` は、送った `examples` の添字つきで、欠けていた欄を埋めた結果である。入っていた欄は変えない。`examples` は末尾に足す新しい例文である。ピンインは pypinyin が付ける。`mode=ja` を付けると、渡した漢字（または例文）の日本語訳だけを返し、`{ja}` になる。例文のときは `sentence=true` にする。この API は書き込みトークンが要る（有料の API を守るため）。

```bash
curl -X POST http://localhost:8094/api/ai/fill \
  -H "Authorization: Bearer $CHILINGO_TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"zh": "蛋糕", "n": 3}'

# 日本語訳だけ
curl -X POST http://localhost:8094/api/ai/fill \
  -H "Authorization: Bearer $CHILINGO_TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"zh": "蛋糕", "mode": "ja"}'
```

### エクスポートの形式

```json
{
  "format": "chilingo/v2",
  "count": 1,
  "words": [
    {
      "uid": "k3v9q2m7xa",
      "zh": "蛋糕",
      "pinyin": "dàngāo",
      "ja": "ケーキ",
      "stars": 1,
      "memorized": false,
      "pos": "名詞",
      "created_at": "2026-01-15T08:30:00Z",
      "examples": [{"zh": "我想吃蛋糕。", "pinyin": "wǒ xiǎng chī dàn gāo.", "ja": "ケーキが食べたい"}]
    }
  ]
}
```

インポートは v1 の TOML も読む。

```toml
[[items]]
zh = "你好"
pinyin = "nǐ hǎo"
ja = "こんにちは"
```

`mode=merge`（既定）は、`uid` が同じ単語を上書きする。`uid` で見つからなければ、漢字とピンイン（声調と空白は無視）が同じ単語を上書きする。どちらもない単語は追加する。上書きしても DB の `uid` は変えない。ファイルに星、覚えたフラグ、例文がない単語は、DB の値をそのまま残す。上書きでは登録時刻 (`created_at`) も変えない。`mode=replace` は今の単語を全部消してから読み込む。このときファイルの `uid` と `created_at` をそのまま使うので、`#w/<uid>` のリンクは消して読み込み直したあとも同じ単語を開く。`uid` のない単語（v1 の TOML など）には新しい `uid` を付ける。

`mode=merge` で、ファイルの単語の `uid` が DB の単語 A に一致し、漢字とピンインは別の単語 B に一致する場合は、`uid` を優先して A を上書きする。B はそのまま残るので、漢字とピンインが同じ単語が2つになる。ファイルの中で同じ `uid` が2回以上出てきた場合は、2回目以降の単語を新しい `uid` で追加し、1回目の単語を上書きしない。`mode=replace` でも同じである。

## 開発

Python は uv、フロントエンドは npm を使う。

```bash
uv sync
make dev-api      # API を 8094 で起動する (CHILINGO_TOKEN=dev)
make dev-web      # Vite を 5173 で起動する. /api は 8094 に中継する
make test         # pytest
make build-web    # frontend/dist を作る. 作ると dev-api だけで画面も出る
```
