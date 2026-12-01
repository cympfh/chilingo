import json

V1_TOML = """
[[items]]
zh = "鸟笼"
pinyin = "niǎolóng"
ja = "鳥かご"

[[items]]
zh = "蛋糕"
pinyin = "dàngāo"
ja = "ケーキ"
"""


def add(client, auth, **kw):
    r = client.post("/api/words", json=kw, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()


# ---- 認証 ----


def test_read_is_public(client):
    assert client.get("/api/words").status_code == 200
    h = client.get("/api/health").json()
    assert h["writable"] is True and h["ai"] is False


def test_writes_need_token(client, auth):
    w = add(client, auth, zh="你好", ja="こんにちは")
    bad = {"Authorization": "Bearer nope"}
    assert client.post("/api/words", json={"zh": "好"}).status_code == 401
    assert client.post("/api/words", json={"zh": "好"}, headers=bad).status_code == 401
    assert client.put(f"/api/words/{w['id']}", json={"zh": "好"}).status_code == 401
    assert client.delete(f"/api/words/{w['id']}").status_code == 401
    assert client.put(f"/api/words/{w['id']}/stars", json={"stars": 1}).status_code == 401
    assert client.post("/api/import", files={"file": ("a.toml", V1_TOML)}).status_code == 401
    assert client.get("/api/auth").status_code == 401
    assert client.get("/api/auth", headers=auth).json() == {"ok": True}


def test_no_token_configured_disables_writes(tmp_path):
    from fastapi.testclient import TestClient

    from chilingo.app import create_app
    from chilingo.config import Settings

    app = create_app(Settings(data_dir=tmp_path, token="", seed_url="", static_dir=tmp_path))
    with TestClient(app) as c:
        assert c.post("/api/words", json={"zh": "好"}, headers={"Authorization": "Bearer "}).status_code == 401
        assert c.get("/api/health").json()["writable"] is False


# ---- CRUD ----


def test_crud(client, auth):
    w = add(client, auth, zh="老虎", pinyin="lǎohǔ", ja="トラ", examples=[{"zh": "老虎很大。", "pinyin": "lǎohǔ hěn dà.", "ja": "トラは大きい"}])
    assert w["stars"] == 0 and w["examples"][0]["ja"] == "トラは大きい"
    assert client.get(f"/api/words/{w['id']}").json()["zh"] == "老虎"

    r = client.put(f"/api/words/{w['id']}", json={"zh": "老虎", "pinyin": "lǎohǔ", "ja": "虎"}, headers=auth)
    assert r.status_code == 200
    assert r.json()["ja"] == "虎" and r.json()["examples"] == []  # PUT は例文も置き換える

    assert client.delete(f"/api/words/{w['id']}", headers=auth).status_code == 204
    assert client.get(f"/api/words/{w['id']}").status_code == 404
    assert client.delete(f"/api/words/{w['id']}", headers=auth).status_code == 404


def test_validation(client, auth):
    assert client.post("/api/words", json={"zh": ""}, headers=auth).status_code == 422
    assert client.post("/api/words", json={"zh": "  "}, headers=auth).status_code == 422
    assert client.post("/api/words", json={"zh": "好", "examples": [{"zh": ""}]}, headers=auth).status_code == 422


# ---- ピンインの自動入力 ----


def test_pinyin_autofill(client, auth):
    w = add(client, auth, zh="你好", ja="こんにちは", examples=[{"zh": "你好，老师。", "ja": "こんにちは, 先生"}])
    assert w["pinyin"] == "nǐhǎo"
    assert w["examples"][0]["pinyin"] == "nǐ hǎo, lǎo shī."
    # 明示したピンインはそのまま
    w2 = add(client, auth, zh="一会儿", pinyin="yíhuìr", ja="しばらく")
    assert w2["pinyin"] == "yíhuìr"
    assert client.get("/api/pinyin", params={"text": "中国"}).json()["pinyin"] == "zhōngguó"


# ---- 星 ----


def test_star_clamp(client, auth):
    w = add(client, auth, zh="猫", ja="ネコ", stars=9)
    assert w["stars"] == 3
    url = f"/api/words/{w['id']}/stars"
    assert client.put(url, json={"stars": 2}, headers=auth).json()["stars"] == 2
    assert client.put(url, json={"stars": -5}, headers=auth).json()["stars"] == 0
    assert client.put(url, json={"stars": 100}, headers=auth).json()["stars"] == 3
    assert client.put("/api/words/9999/stars", json={"stars": 1}, headers=auth).status_code == 404


def test_search_and_sort(client, auth):
    add(client, auth, zh="绿色", pinyin="lǜsè", ja="緑", stars=1)
    add(client, auth, zh="你好", ja="こんにちは", stars=3)
    add(client, auth, zh="蛋糕", ja="ケーキ")

    def q(**p):
        return [w["zh"] for w in client.get("/api/words", params=p).json()]

    assert q(q="nihao") == ["你好"]  # 声調なし
    assert q(q="ni3 hao3") == ["你好"]  # 数字の声調
    assert q(q="lvse") == ["绿色"] and q(q="lüsè") == ["绿色"]
    assert q(q="ケーキ") == ["蛋糕"]
    assert q(q="蛋") == ["蛋糕"]
    assert q(sort="stars") == ["你好", "绿色", "蛋糕"]
    assert q(min_stars=1) == ["绿色", "你好"]


# ---- インポートとエクスポート ----


def test_import_v1_toml(client, auth):
    r = client.post("/api/import", files={"file": ("chilingo.toml", V1_TOML)}, headers=auth)
    assert r.json() == {"added": 2, "updated": 0, "total": 2}
    words = client.get("/api/words").json()
    assert [w["zh"] for w in words] == ["鸟笼", "蛋糕"]
    assert words[0]["pinyin"] == "niǎolóng" and words[0]["stars"] == 0


def test_export_import_roundtrip(client, auth):
    w = add(client, auth, zh="老虎", ja="トラ", stars=2, examples=[{"zh": "老虎来了。", "ja": "トラが来た"}])
    exp = client.get("/api/export")
    assert "attachment" in exp.headers["content-disposition"]
    data = exp.json()
    assert data["format"] == "chilingo/v2" and data["count"] == 1
    assert data["words"][0]["stars"] == 2 and data["words"][0]["examples"][0]["zh"] == "老虎来了。"

    # 星を変えてから, エクスポートを merge で戻すと星も戻る
    client.put(f"/api/words/{w['id']}/stars", json={"stars": 0}, headers=auth)
    blob = json.dumps(data, ensure_ascii=False)
    r = client.post("/api/import", files={"file": ("x.json", blob)}, headers=auth)
    assert r.json() == {"added": 0, "updated": 1, "total": 1}
    assert client.get(f"/api/words/{w['id']}").json()["stars"] == 2

    # replace は全部入れ替える
    r = client.post("/api/import", params={"mode": "replace"}, files={"file": ("a.toml", V1_TOML)}, headers=auth)
    assert r.json()["total"] == 2
    r = client.post("/api/import", params={"mode": "replace"}, files={"file": ("x.json", blob)}, headers=auth)
    got = client.get("/api/words").json()
    assert len(got) == 1 and got[0]["stars"] == 2 and got[0]["examples"][0]["ja"] == "トラが来た"


def test_merge_keeps_examples_and_stars_from_v1(client, auth):
    w = add(client, auth, zh="蛋糕", ja="ケーキ", stars=3, examples=[{"zh": "我要蛋糕。", "ja": "ケーキが欲しい"}])
    r = client.post("/api/import", files={"file": ("a.toml", V1_TOML)}, headers=auth)
    assert r.json() == {"added": 1, "updated": 1, "total": 2}
    got = client.get(f"/api/words/{w['id']}").json()
    assert got["stars"] == 3 and len(got["examples"]) == 1  # v1 には星も例文もないので残す


def test_import_errors(client, auth):
    def post(body):
        return client.post("/api/import", files={"file": ("x", body)}, headers=auth)

    assert post("not = [valid").status_code == 422
    assert post('{"words": "x"}').status_code == 422
    assert post('{"words": [{"ja": "no zh"}]}').status_code == 422
    assert client.post("/api/import", params={"mode": "bad"}, files={"file": ("a.toml", V1_TOML)}, headers=auth).status_code == 422
    assert client.get("/api/words").json() == []


def test_seed_on_first_run(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from chilingo import app as appmod
    from chilingo.config import Settings

    src = tmp_path / "v1.toml"
    src.write_text(V1_TOML, encoding="utf-8")
    s = Settings(data_dir=tmp_path, token="t", seed_url=src.as_uri(), static_dir=tmp_path)
    with TestClient(appmod.create_app(s)) as c:
        assert c.get("/api/health").json()["words"] == 2
    # 2回目は空でないので取り込まない
    with TestClient(appmod.create_app(s)) as c:
        assert c.get("/api/health").json()["words"] == 2


def make_dist(settings):
    settings.static_dir.mkdir()
    (settings.static_dir / "index.html").write_text("<html>app</html>")
    (settings.static_dir / "favicon.svg").write_text("<svg/>")
    (settings.static_dir / "assets").mkdir()
    (settings.static_dir / "assets" / "index-abc.js").write_text("console.log(1)")


def test_spa_serves_root_and_files(client, settings):
    make_dist(settings)
    r = client.get("/")
    assert r.status_code == 200 and "app" in r.text
    r = client.get("/assets/index-abc.js")
    assert r.status_code == 200 and "console" in r.text and "immutable" in r.headers["cache-control"]
    assert client.get("/favicon.svg").status_code == 200


def test_spa_missing_assets_and_api_are_404(client, settings):
    make_dist(settings)
    for path in [
        "/api/nope",
        "/assets/missing.js",
        "/foo/assets/index-abc.js",
        "/foo/bar/assets/index-abc.js",
        "/foo/api/words",
        "/foo/bar/api/tts?text=a",
        "/favicon.ico",
        "/foo/favicon.svg",
    ]:
        r = client.get(path, follow_redirects=False)
        assert r.status_code == 404, path
        assert "<html>" not in r.text, path


def test_spa_unknown_paths_redirect_to_app_root(client, settings):
    make_dist(settings)
    # Location は相対パスなので, /chilingo/ を外して転送するプロキシの下でも /chilingo/ に戻る
    for path, loc in [
        ("/foo", "./"),
        ("/foo/", "../"),
        ("/foo/bar", "../"),
        ("/foo/bar/", "../../"),
        ("/a/b/c", "../../"),
        ("/foo%2Fbar", "./"),  # %2F はブラウザから見ると区切りではない
        ("/a/foo%2Fbar", "../"),
    ]:
        r = client.get(path, follow_redirects=False)
        assert r.status_code == 302, path
        assert r.headers["location"] == loc, path
    # 相対の Location を解決すると根元に戻る
    from urllib.parse import urljoin

    for prefix in ("http://x/", "http://x/chilingo/"):
        for path in ("foo", "foo/", "foo/bar", "foo/bar/", "a/b/c"):
            loc = client.get("/" + path, follow_redirects=False).headers["location"]
            assert urljoin(prefix + path, loc) == prefix, (prefix, path)
    r = client.get("/foo/bar")  # リダイレクトを辿ると index.html
    assert r.status_code == 200 and "app" in r.text


def test_merge_keeps_same_zh_with_different_reading(client, auth):
    # v1 には 你好 が読み違いで2件ある (閩南語と広東語)
    toml = """
[[items]]
zh = "你好"
pinyin = "lí hó"
ja = "台湾の挨拶"

[[items]]
zh = "你好"
pinyin = "néih hóu"
ja = "香港の挨拶"
"""
    r = client.post("/api/import", files={"file": ("a.toml", toml)}, headers=auth)
    assert r.json() == {"added": 2, "updated": 0, "total": 2}
    blob = client.get("/api/export").content
    r = client.post("/api/import", files={"file": ("x.json", blob)}, headers=auth)
    assert r.json() == {"added": 0, "updated": 2, "total": 2}
    assert sorted(w["ja"] for w in client.get("/api/words").json()) == ["台湾の挨拶", "香港の挨拶"]


# ---- 覚えたフラグ ----


def test_memorized_flag(client, auth):
    w = add(client, auth, zh="你好", ja="こんにちは")
    assert w["memorized"] is False
    url = f"/api/words/{w['id']}/memorized"
    assert client.put(url, json={"memorized": True}).status_code == 401
    r = client.put(url, json={"memorized": True}, headers=auth)
    assert r.json() == {"id": w["id"], "memorized": True}
    assert client.get(f"/api/words/{w['id']}").json()["memorized"] is True
    assert client.put("/api/words/9999/memorized", json={"memorized": True}, headers=auth).status_code == 404
    assert client.put(url, json={"memorized": "maybe"}, headers=auth).status_code == 422
    # 星とは別物: 星を変えても覚えたは変わらない
    client.put(f"/api/words/{w['id']}/stars", json={"stars": 2}, headers=auth)
    got = client.get(f"/api/words/{w['id']}").json()
    assert got["memorized"] is True and got["stars"] == 2
    # 編集で memorized を省くと今の値を保つ. 指定すれば変わる
    assert client.put(f"/api/words/{w['id']}", json={"zh": "你好", "ja": "やあ"}, headers=auth).json()["memorized"] is True
    assert client.put(f"/api/words/{w['id']}", json={"zh": "你好", "memorized": False}, headers=auth).json()["memorized"] is False
    assert add(client, auth, zh="谢谢", memorized=True)["memorized"] is True


def test_test_pool_filters(client, auth):
    a = add(client, auth, zh="一", stars=2, memorized=True)
    b = add(client, auth, zh="二", stars=1)
    c = add(client, auth, zh="三")
    d = add(client, auth, zh="四", stars=3, memorized=False)

    def ids(**params):
        return [w["id"] for w in client.get("/api/words", params=params).json()]

    assert ids() == [a["id"], b["id"], c["id"], d["id"]]
    assert ids(memorized="true") == [a["id"]]
    assert ids(memorized="false") == [b["id"], c["id"], d["id"]]
    assert ids(min_stars=1) == [a["id"], b["id"], d["id"]]
    # 星付きだけ かつ まだ覚えていないものだけ
    assert ids(min_stars=1, memorized="false") == [b["id"], d["id"]]
    assert ids(min_stars=2, memorized="false", sort="stars") == [d["id"]]


def test_memorized_export_import(client, auth):
    w = add(client, auth, zh="老虎", ja="トラ", memorized=True)
    data = client.get("/api/export").json()
    assert data["words"][0]["memorized"] is True
    # merge: ファイルに memorized がなければ (v1 TOML) 今の値を保つ
    client.post("/api/import", files={"file": ("v1.toml", '[[items]]\nzh = "老虎"\npinyin = "lǎohǔ"\nja = "トラ!"\n')}, headers=auth)
    got = client.get(f"/api/words/{w['id']}").json()
    assert got["memorized"] is True and got["ja"] == "トラ!"
    # merge: ファイルにあればその値にする
    data["words"][0]["memorized"] = False
    client.post("/api/import", files={"file": ("e.json", json.dumps(data))}, headers=auth)
    assert client.get(f"/api/words/{w['id']}").json()["memorized"] is False
    # replace でも保たれる. TOML の 1/0 も受け付ける
    toml = '[[items]]\nzh = "猫"\nja = "ネコ"\nmemorized = 1\n'
    client.post("/api/import?mode=replace", files={"file": ("x.toml", toml)}, headers=auth)
    ws = client.get("/api/words").json()
    assert [(x["zh"], x["memorized"]) for x in ws] == [("猫", True)]


def test_migrates_db_without_memorized_column(tmp_path):
    import sqlite3

    from chilingo.db import DB

    path = tmp_path / "old.db"
    con = sqlite3.connect(path)
    con.executescript(
        """
        CREATE TABLE words (
            id INTEGER PRIMARY KEY AUTOINCREMENT, zh TEXT NOT NULL, pinyin TEXT NOT NULL, ja TEXT NOT NULL,
            stars INTEGER NOT NULL DEFAULT 0 CHECK (stars BETWEEN 0 AND 3),
            created_at TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL DEFAULT ''
        );
        INSERT INTO words (zh, pinyin, ja, stars) VALUES ('你好', 'nǐhǎo', 'こんにちは', 2);
        """
    )
    con.commit()
    con.close()
    db = DB(path)
    [w] = db.list_words()
    assert w["memorized"] is False and w["stars"] == 2 and w["pos"] is None
    assert db.set_memorized(w["id"], True) is True
    assert DB(path).get_word(w["id"])["memorized"] is True  # 二度目に開いても壊れない


# ---- 固定 ID (uid) ----


def test_uid_is_generated_and_stable(client, auth):
    w = add(client, auth, zh="你好", ja="こんにちは")
    uid = w["uid"]
    assert isinstance(uid, str) and len(uid) >= 8
    assert add(client, auth, zh="谢谢")["uid"] != uid
    assert client.get(f"/api/words/uid/{uid}").json()["id"] == w["id"]
    assert client.get("/api/words/uid/nope").status_code == 404
    # 編集, 星, 覚えたでは変わらない. 送っても無視する
    client.put(f"/api/words/{w['id']}", json={"zh": "你好呀", "uid": "hacked"}, headers=auth)
    client.put(f"/api/words/{w['id']}/stars", json={"stars": 3}, headers=auth)
    client.put(f"/api/words/{w['id']}/memorized", json={"memorized": True}, headers=auth)
    assert client.get(f"/api/words/{w['id']}").json()["uid"] == uid


def test_uid_survives_export_and_replace_import(client, auth):
    a = add(client, auth, zh="老虎", ja="トラ")
    b = add(client, auth, zh="蛋糕", ja="ケーキ")
    data = client.get("/api/export").json()
    assert [w["uid"] for w in data["words"]] == [a["uid"], b["uid"]]
    # 全部消して読み込み直すと数値の id は変わるが, uid は残る
    r = client.post("/api/import?mode=replace", files={"file": ("e.json", json.dumps(data))}, headers=auth)
    assert r.status_code == 200, r.text
    ws = client.get("/api/words").json()
    assert {w["zh"]: w["uid"] for w in ws} == {"老虎": a["uid"], "蛋糕": b["uid"]}
    assert ws[0]["id"] != a["id"]
    assert client.get(f"/api/words/uid/{a['uid']}").json()["zh"] == "老虎"


def test_uid_on_merge_import(client, auth):
    a = add(client, auth, zh="老虎", ja="トラ")
    # v1 TOML (uid なし) で上書きしても uid は変わらない
    client.post("/api/import", files={"file": ("v1.toml", '[[items]]\nzh = "老虎"\npinyin = "lǎohǔ"\nja = "虎"\n')}, headers=auth)
    assert client.get(f"/api/words/uid/{a['uid']}").json()["ja"] == "虎"
    # uid が同じなら, 漢字を直したファイルでも同じ単語として上書きする
    data = {"format": "chilingo/v2", "words": [{"uid": a["uid"], "zh": "老虎儿", "ja": "トラ"}]}
    client.post("/api/import", files={"file": ("e.json", json.dumps(data))}, headers=auth)
    ws = client.get("/api/words").json()
    assert [(w["uid"], w["zh"]) for w in ws] == [(a["uid"], "老虎儿")]
    # 新しい単語はファイルの uid を使う. 重複や不正な uid は作り直す
    data = {"words": [
        {"uid": "abc1234567", "zh": "猫"},
        {"uid": "abc1234567", "zh": "狗"},
        {"uid": "bad uid!", "zh": "鱼"},
    ]}
    client.post("/api/import?mode=replace", files={"file": ("e.json", json.dumps(data))}, headers=auth)
    uids = {w["zh"]: w["uid"] for w in client.get("/api/words").json()}
    assert uids["猫"] == "abc1234567"
    assert uids["狗"] not in ("abc1234567", "") and uids["鱼"] != "bad uid!"
    assert len(set(uids.values())) == 3


def test_migration_adds_uids(tmp_path):
    import sqlite3

    from chilingo.db import DB

    path = tmp_path / "old.db"
    con = sqlite3.connect(path)
    con.executescript(
        """
        CREATE TABLE words (
            id INTEGER PRIMARY KEY AUTOINCREMENT, zh TEXT NOT NULL, pinyin TEXT NOT NULL, ja TEXT NOT NULL,
            stars INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL DEFAULT ''
        );
        INSERT INTO words (zh, pinyin, ja) VALUES ('你好', 'nǐhǎo', 'a'), ('谢谢', 'xièxie', 'b');
        """
    )
    con.commit()
    con.close()
    uids = [w["uid"] for w in DB(path).list_words()]
    assert all(uids) and len(set(uids)) == 2
    assert [w["uid"] for w in DB(path).list_words()] == uids  # 開き直しても変わらない


def test_uid_format(client, auth):
    from chilingo.db import UID_RE, new_uid

    assert all(UID_RE.match(new_uid()) for _ in range(50))
    assert UID_RE.match(add(client, auth, zh="一")["uid"])
    for bad in ("abc123", "ABCDEFGHIJ", "abcdefghi-", "abcdefghijk"):
        assert not UID_RE.match(bad)


def test_merge_duplicate_uid_in_file(client, auth):
    data = {"words": [
        {"uid": "aaaaaaaaaa", "zh": "猫", "ja": "ネコ"},
        {"uid": "aaaaaaaaaa", "zh": "狗", "ja": "イヌ"},
    ]}
    r = client.post("/api/import", files={"file": ("e.json", json.dumps(data))}, headers=auth)
    assert r.json()["added"] == 2
    ws = {w["zh"]: w for w in client.get("/api/words").json()}
    assert ws["猫"]["uid"] == "aaaaaaaaaa" and ws["猫"]["ja"] == "ネコ"  # 1つ目は上書きされない
    assert ws["狗"]["uid"] != "aaaaaaaaaa"
    # DB にすでにある uid が, ファイルの中で2回出てくる場合も同じ
    data = {"words": [
        {"uid": "aaaaaaaaaa", "zh": "猫", "ja": "ねこ"},
        {"uid": "aaaaaaaaaa", "zh": "鱼", "ja": "サカナ"},
    ]}
    r = client.post("/api/import", files={"file": ("e.json", json.dumps(data))}, headers=auth)
    assert r.json() == {"added": 1, "updated": 1, "total": 3}
    ws = {w["zh"]: w for w in client.get("/api/words").json()}
    assert ws["猫"]["ja"] == "ねこ" and ws["猫"]["uid"] == "aaaaaaaaaa"
    assert ws["鱼"]["uid"] not in ("aaaaaaaaaa", ws["狗"]["uid"])


def test_merge_uid_wins_over_kanji(client, auth):
    a = add(client, auth, zh="老虎", ja="トラ")
    b = add(client, auth, zh="蛋糕", ja="ケーキ")
    # uid は A, 漢字とピンインは B を指す
    data = {"words": [{"uid": a["uid"], "zh": "蛋糕", "pinyin": b["pinyin"], "ja": "ケーキ(A)"}]}
    r = client.post("/api/import", files={"file": ("e.json", json.dumps(data))}, headers=auth)
    assert r.json() == {"added": 0, "updated": 1, "total": 2}
    got_a = client.get(f"/api/words/uid/{a['uid']}").json()
    got_b = client.get(f"/api/words/uid/{b['uid']}").json()
    assert (got_a["zh"], got_a["ja"]) == ("蛋糕", "ケーキ(A)")
    assert (got_b["zh"], got_b["ja"]) == ("蛋糕", "ケーキ")


def _old_db(path, with_uid_rows=None):
    import sqlite3

    con = sqlite3.connect(path)
    # 先に WAL にしておく. 後から複数接続が同時に journal_mode=WAL すると database is locked になることがある
    con.execute("PRAGMA journal_mode=WAL")
    cols = ", uid TEXT" if with_uid_rows is not None else ""
    con.executescript(
        f"""
        CREATE TABLE words (
            id INTEGER PRIMARY KEY AUTOINCREMENT, zh TEXT NOT NULL, pinyin TEXT NOT NULL, ja TEXT NOT NULL,
            stars INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL DEFAULT ''{cols}
        );
        """
    )
    rows = with_uid_rows or [("你好", None), ("谢谢", None), ("再见", None)]
    for zh, uid in rows:
        if with_uid_rows is None:
            con.execute("INSERT INTO words (zh, pinyin, ja) VALUES (?, '', '')", (zh,))
        else:
            con.execute("INSERT INTO words (zh, pinyin, ja, uid) VALUES (?, '', '', ?)", (zh, uid))
    con.commit()
    con.close()


def test_migration_fixes_duplicate_and_empty_uids(tmp_path):
    from chilingo.db import DB

    path = tmp_path / "dup.db"
    _old_db(path, [("一", "aaaaaaaaaa"), ("二", "aaaaaaaaaa"), ("三", None), ("四", ""), ("五", "bbbbbbbbbb")])
    ws = {w["zh"]: w["uid"] for w in DB(path).list_words()}
    assert ws["一"] == "aaaaaaaaaa" and ws["五"] == "bbbbbbbbbb"  # 1つ目と, 正しい uid は残す
    assert len(set(ws.values())) == 5 and all(ws.values())
    assert {w["zh"]: w["uid"] for w in DB(path).list_words()} == ws


def test_migration_tolerates_duplicate_column(tmp_path):
    from chilingo.db import DB

    path = tmp_path / "old.db"
    _old_db(path)
    db = DB(path)
    db._add_column("uid TEXT")  # 別のプロセスが先に足していた場合. エラーにしない
    db._add_column("memorized INTEGER NOT NULL DEFAULT 0")
    import sqlite3

    try:
        db._add_column("bad syntax here (")
    except sqlite3.OperationalError:
        pass
    else:
        raise AssertionError("duplicate column name 以外のエラーは投げる")


def test_concurrent_migration(tmp_path):
    import threading

    from chilingo.db import DB

    for n in range(5):
        path = tmp_path / f"c{n}.db"
        _old_db(path)
        barrier = threading.Barrier(4)
        errors, dbs = [], []

        def open_db():
            try:
                barrier.wait()
                dbs.append(DB(path))
            except Exception as e:  # noqa: BLE001
                errors.append(e)

        ts = [threading.Thread(target=open_db) for _ in range(4)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        assert errors == []
        uids = [w["uid"] for w in DB(path).list_words()]
        assert len(uids) == 3 and len(set(uids)) == 3 and all(uids)


def resolve(base: str, ref: str) -> str:
    """ブラウザと同じく相対 URL を解決する (RFC 3986 5.2). urllib.parse.urljoin は空のセグメントを詰めてしまうので使わない."""
    from urllib.parse import urlsplit

    u = urlsplit(base)
    path = u.path[: u.path.rfind("/") + 1] + ref
    out: list[str] = []
    while path:
        if path.startswith("../"):
            path = path[3:]
        elif path.startswith("./"):
            path = path[2:]
        elif path.startswith("/./"):
            path = path[2:]
        elif path == "/.":
            path = "/"
        elif path.startswith("/../") or path == "/..":
            path = "/" + path[4:] if path.startswith("/../") else "/"
            if out:
                out.pop()
        elif path in (".", ".."):
            path = ""
        else:
            i = path.find("/", 1)
            seg, path = (path, "") if i < 0 else (path[:i], path[i:])
            out.append(seg)
    return f"{u.scheme}://{u.netloc}{''.join(out)}"


def test_resolve_matches_browser():
    # 値は Node の WHATWG URL (new URL(ref, base)) で確かめたもの
    assert resolve("http://x/chilingo//", "../") == "http://x/chilingo/"
    assert resolve("http://x//foo/bar", "../../") == "http://x/"
    assert resolve("http://x/chilingo/foo", "./") == "http://x/chilingo/"
    assert resolve("http://x/a/b/c", "../../") == "http://x/"


def test_spa_double_slash_paths_do_not_loop(client, settings):
    make_dist(settings)
    for path in ("//", "///", "//foo", "//foo/", "//foo/bar", "///foo//bar"):
        for prefix in ("http://x", "http://x/chilingo"):
            # 接頭辞を外して転送するプロキシと同じく, アプリには prefix より後ろだけが届く
            url = prefix + path
            app_path, seen = path, []
            for _ in range(5):
                r = client.get("http://testserver" + app_path, follow_redirects=False)
                if r.status_code == 200:
                    break
                assert r.status_code == 302, (path, r.status_code)
                url = resolve(url, r.headers["location"])
                assert url not in seen, ("リダイレクトが続く", path, seen)
                seen.append(url)
                app_path = url[len(prefix):] or "/"
            else:
                raise AssertionError(("リダイレクトが終わらない", path, seen))
            assert url == prefix + "/", (path, prefix, url)
            assert "app" in r.text


def test_migration_regenerates_malformed_uids(tmp_path):
    from chilingo.db import DB, UID_RE

    path = tmp_path / "bad.db"
    _old_db(path, [("一", "abc123"), ("二", "ABCDEFGHIJ"), ("三", "bad uid!"), ("四", "k3v9q2m7xa"), ("五", "k3v9q2m7xa")])
    ws = {w["zh"]: w["uid"] for w in DB(path).list_words()}
    assert ws["四"] == "k3v9q2m7xa"  # 正しい形の1つ目は残す
    assert all(UID_RE.match(u) for u in ws.values()) and len(set(ws.values())) == 5
    assert {w["zh"]: w["uid"] for w in DB(path).list_words()} == ws


# ---- 登録時刻と古い順・新しい順 ----


def test_created_at_set_on_insert_and_stable_on_update(client, auth):
    from chilingo.db import CREATED_RE

    w = add(client, auth, zh="猫", ja="ネコ")
    assert CREATED_RE.match(w["created_at"])
    r = client.put(f"/api/words/{w['id']}", json={"zh": "猫", "pinyin": w["pinyin"], "ja": "ねこ"}, headers=auth)
    assert r.status_code == 200 and r.json()["created_at"] == w["created_at"]


def test_sort_old_and_new(client, auth):
    data = {
        "words": [
            {"uid": "aaaaaaaaaa", "zh": "一", "ja": "1", "created_at": "2020-01-01T00:00:00Z"},
            {"uid": "bbbbbbbbbb", "zh": "二", "ja": "2", "created_at": "2024-06-15T12:00:00Z"},
            {"uid": "cccccccccc", "zh": "三", "ja": "3", "created_at": "2022-12-31T23:59:59Z"},
            {"uid": "dddddddddd", "zh": "四", "ja": "4", "created_at": "2024-06-15T12:00:00Z"},
        ]
    }
    r = client.post("/api/import?mode=replace", files={"file": ("e.json", json.dumps(data))}, headers=auth)
    assert r.status_code == 200
    def zhs(**p):
        return [w["zh"] for w in client.get("/api/words", params=p).json()]

    assert zhs() == ["一", "二", "三", "四"]  # 既定は id 順
    assert zhs(sort="id") == ["一", "二", "三", "四"]
    # 古い順: created_at 昇順, 同じ秒なら id 昇順 (二 が 四 より先)
    assert zhs(sort="old") == ["一", "三", "二", "四"]
    # 新しい順: created_at 降順, 同じ秒なら id 降順 (四 が 二 より先)
    assert zhs(sort="new") == ["四", "二", "三", "一"]
    assert zhs(sort="created") == zhs(sort="new")  # created は new の別名
    assert client.get("/api/words", params={"sort": "nope"}).status_code == 422


def test_created_at_export_import_roundtrip(client, auth):
    data = {
        "words": [
            {"uid": "aaaaaaaaaa", "zh": "一", "ja": "1", "created_at": "2020-01-01T00:00:00Z"},
            {"uid": "bbbbbbbbbb", "zh": "二", "ja": "2", "created_at": "2024-06-15T12:00:00Z"},
        ]
    }
    client.post("/api/import?mode=replace", files={"file": ("e.json", json.dumps(data))}, headers=auth)
    exp = client.get("/api/export").json()
    assert [w["created_at"] for w in exp["words"]] == ["2020-01-01T00:00:00Z", "2024-06-15T12:00:00Z"]

    # replace で戻すと登録時刻もそのまま
    client.post("/api/import?mode=replace", files={"file": ("e.json", json.dumps(exp))}, headers=auth)
    got = client.get("/api/words").json()
    assert [(w["uid"], w["zh"], w["created_at"]) for w in got] == [
        ("aaaaaaaaaa", "一", "2020-01-01T00:00:00Z"),
        ("bbbbbbbbbb", "二", "2024-06-15T12:00:00Z"),
    ]

    # merge で既存の単語の created_at は変えない
    data2 = {
        "words": [
            {"uid": "aaaaaaaaaa", "zh": "一", "ja": "いち", "created_at": "1999-01-01T00:00:00Z"},
            {"uid": "cccccccccc", "zh": "三", "ja": "3", "created_at": "2021-03-01T00:00:00Z"},
        ]
    }
    r = client.post("/api/import", files={"file": ("e.json", json.dumps(data2))}, headers=auth)
    assert r.json() == {"added": 1, "updated": 1, "total": 3}
    ws = {w["zh"]: w for w in client.get("/api/words").json()}
    assert ws["一"]["ja"] == "いち" and ws["一"]["created_at"] == "2020-01-01T00:00:00Z"
    assert ws["三"]["created_at"] == "2021-03-01T00:00:00Z"


def test_import_ignores_invalid_created_at(client, auth):
    from chilingo.db import CREATED_RE

    data = {"words": [{"uid": "aaaaaaaaaa", "zh": "一", "ja": "1", "created_at": "yesterday"}]}
    client.post("/api/import?mode=replace", files={"file": ("e.json", json.dumps(data))}, headers=auth)
    w = client.get("/api/words").json()[0]
    assert CREATED_RE.match(w["created_at"]) and w["created_at"] != "yesterday"


def test_migration_adds_created_at_in_id_order(tmp_path):
    import sqlite3

    from chilingo.db import CREATED_RE, DB, created_from_id

    path = tmp_path / "old.db"
    con = sqlite3.connect(path)
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(
        """
        CREATE TABLE words (
            id INTEGER PRIMARY KEY AUTOINCREMENT, zh TEXT NOT NULL, pinyin TEXT NOT NULL, ja TEXT NOT NULL,
            stars INTEGER NOT NULL DEFAULT 0
        );
        INSERT INTO words (zh, pinyin, ja) VALUES ('一', 'yī', '1'), ('二', 'èr', '2'), ('三', 'sān', '3');
        """
    )
    con.commit()
    con.close()
    ws = DB(path).list_words()
    assert [w["zh"] for w in ws] == ["一", "二", "三"]
    assert all(CREATED_RE.match(w["created_at"]) for w in ws)
    assert [w["created_at"] for w in ws] == [created_from_id(w["id"]) for w in ws]
    assert ws[0]["created_at"] < ws[1]["created_at"] < ws[2]["created_at"]
    # 開き直しても変わらない
    assert [w["created_at"] for w in DB(path).list_words()] == [w["created_at"] for w in ws]


def test_migration_fills_empty_created_at(tmp_path):
    from chilingo.db import CREATED_RE, DB, created_from_id

    path = tmp_path / "empty.db"
    _old_db(path)
    ws = DB(path).list_words()
    assert all(CREATED_RE.match(w["created_at"]) for w in ws)
    assert [w["created_at"] for w in ws] == [created_from_id(w["id"]) for w in ws]
    assert [w["created_at"] for w in DB(path).list_words()] == [w["created_at"] for w in ws]


# ---- 品詞 (pos) ----


def test_pos_create_get_export(client, auth):
    w = add(client, auth, zh="蛋糕", ja="ケーキ", pos="名詞")
    assert w["pos"] == "名詞"
    assert client.get(f"/api/words/{w['id']}").json()["pos"] == "名詞"
    unset = add(client, auth, zh="你好", ja="こんにちは")
    assert unset["pos"] is None
    data = client.get("/api/export").json()
    by_zh = {x["zh"]: x for x in data["words"]}
    assert by_zh["蛋糕"]["pos"] == "名詞"
    assert by_zh["你好"]["pos"] is None


def test_pos_put_omit_keeps_and_null_clears(client, auth):
    w = add(client, auth, zh="会", ja="〜できる", pos="助動詞")
    url = f"/api/words/{w['id']}"
    # 省くと今の値を残す
    got = client.put(url, json={"zh": "会", "ja": "可能"}, headers=auth).json()
    assert got["pos"] == "助動詞"
    # 空文字と null で未設定に戻す
    assert client.put(url, json={"zh": "会", "ja": "可能", "pos": ""}, headers=auth).json()["pos"] is None
    client.put(url, json={"zh": "会", "ja": "可能", "pos": "動詞"}, headers=auth)
    assert client.put(url, json={"zh": "会", "ja": "可能", "pos": None}, headers=auth).json()["pos"] is None


def test_pos_rejects_unknown(client, auth):
    r = client.post("/api/words", json={"zh": "会", "ja": "会う", "pos": "名詞x"}, headers=auth)
    assert r.status_code == 422
    w = add(client, auth, zh="会", ja="会う")
    r = client.put(f"/api/words/{w['id']}", json={"zh": "会", "ja": "会う", "pos": "noun"}, headers=auth)
    assert r.status_code == 422
    assert client.get(f"/api/words/{w['id']}").json()["pos"] is None


def test_pos_list_filter(client, auth):
    a = add(client, auth, zh="蛋糕", ja="ケーキ", pos="名詞")
    b = add(client, auth, zh="走", ja="歩く", pos="動詞")
    c = add(client, auth, zh="会", ja="〜できる", pos="助動詞")
    d = add(client, auth, zh="你好", ja="こんにちは")
    ids = lambda **kw: [w["id"] for w in client.get("/api/words", params=kw).json()]
    assert ids(pos="名詞") == [a["id"]]
    assert ids(pos="動詞") == [b["id"]]
    assert ids(pos="助動詞") == [c["id"]]
    assert ids(pos="none") == [d["id"]]
    assert set(ids()) == {a["id"], b["id"], c["id"], d["id"]}
    assert client.get("/api/words", params={"pos": "noun"}).status_code == 422


def test_pos_merge_same_zh_pinyin_different_pos(client, auth):
    # 同じ漢字・ピンインでも品詞が違えば別の単語
    import json

    a = add(client, auth, zh="会", ja="〜できる", pos="助動詞")
    b = add(client, auth, zh="会", ja="会合", pos="動詞")
    assert a["id"] != b["id"]
    payload = {
        "format": "chilingo/v2",
        "words": [
            {"zh": "会", "pinyin": a["pinyin"], "ja": "できるよ", "pos": "助動詞"},
            {"zh": "会", "pinyin": b["pinyin"], "ja": "会うよ", "pos": "動詞"},
        ],
    }
    r = client.post("/api/import", files={"file": ("x.json", json.dumps(payload))}, headers=auth)
    assert r.status_code == 200
    ws = [w for w in client.get("/api/words").json() if w["zh"] == "会"]
    assert len(ws) == 2
    by_pos = {w["pos"]: w for w in ws}
    assert by_pos["助動詞"]["ja"] == "できるよ" and by_pos["助動詞"]["id"] == a["id"]
    assert by_pos["動詞"]["ja"] == "会うよ" and by_pos["動詞"]["id"] == b["id"]


def test_migrates_db_without_pos_column(tmp_path):
    import sqlite3

    from chilingo.db import DB

    path = tmp_path / "old-pos.db"
    con = sqlite3.connect(path)
    con.executescript(
        """
        CREATE TABLE words (
            id INTEGER PRIMARY KEY AUTOINCREMENT, zh TEXT NOT NULL, pinyin TEXT NOT NULL, ja TEXT NOT NULL,
            stars INTEGER NOT NULL DEFAULT 0 CHECK (stars BETWEEN 0 AND 3),
            memorized INTEGER NOT NULL DEFAULT 0 CHECK (memorized IN (0, 1)),
            created_at TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL DEFAULT ''
        );
        INSERT INTO words (zh, pinyin, ja, stars) VALUES ('你好', 'nǐhǎo', 'こんにちは', 1);
        """
    )
    con.commit()
    con.close()
    db = DB(path)
    [w] = db.list_words()
    assert w["pos"] is None
    db.update_word(w["id"], {"zh": "你好", "pinyin": "nǐhǎo", "ja": "こんにちは", "pos": "感嘆詞"})
    assert DB(path).get_word(w["id"])["pos"] == "感嘆詞"
