import json

import pytest
from fastapi.testclient import TestClient

from chilingo import ai
from chilingo.app import create_app
from chilingo.config import Settings
from chilingo.pinyin import to_pinyin

TOKEN = "test-token"


@pytest.fixture
def settings(tmp_path):
    return Settings(
        data_dir=tmp_path,
        token=TOKEN,
        seed_url="",
        static_dir=tmp_path / "dist",
        xai_api_key="test-xai-key",
    )


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as c:
        yield c


@pytest.fixture
def auth():
    return {"Authorization": f"Bearer {TOKEN}"}


FAKE = {
    "ja": "こんにちは",
    "examples": [
        {"zh": "你好，老师。", "ja": "こんにちは, 先生。"},
        {"zh": "大家好，你好吗？", "ja": "みなさんこんにちは, 元気ですか。"},
        {"zh": "你好！", "ja": "やあ！"},
    ],
}


def _ok(_api_key, _messages, timeout=90.0, response_format=None):  # noqa: ARG001
    return json.dumps(FAKE)


def test_health_reports_ai(client):
    h = client.get("/api/health").json()
    assert h["ai"] is True
    assert h["writable"] is True


def test_health_ai_false_without_key(tmp_path):
    s = Settings(data_dir=tmp_path, token=TOKEN, seed_url="", static_dir=tmp_path, xai_api_key="")
    with TestClient(create_app(s)) as c:
        assert c.get("/api/health").json()["ai"] is False
        r = c.post("/api/ai/fill", json={"zh": "你好"}, headers={"Authorization": f"Bearer {TOKEN}"})
        assert r.status_code == 503
        assert "XAI_API_KEY" in r.json()["detail"]


def test_fill_needs_token(client):
    assert client.post("/api/ai/fill", json={"zh": "你好"}).status_code == 401
    assert client.post(
        "/api/ai/fill", json={"zh": "你好"}, headers={"Authorization": "Bearer nope"}
    ).status_code == 401


def test_fill_success_uses_pypinyin(client, auth, monkeypatch):
    monkeypatch.setattr(ai, "complete", _ok)
    r = client.post("/api/ai/fill", json={"zh": "你好", "n": 3}, headers=auth)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ja"] == "こんにちは"
    assert len(body["examples"]) == 3
    for ex, src in zip(body["examples"], FAKE["examples"], strict=True):
        assert ex["zh"] == src["zh"]
        assert ex["ja"] == src["ja"]
        assert ex["pinyin"] == to_pinyin(src["zh"], sentence=True)
        # モデルがピンインを返さなくても, こちらで付いている
        assert "pinyin" not in src


def test_fill_passes_context_and_caps_n(client, auth, monkeypatch):
    seen = {}

    def capture(api_key, messages, timeout=90.0, response_format=None):  # noqa: ARG001
        seen["key"] = api_key
        seen["user"] = messages[1]["content"]
        # 5件返しても n=2 なら2件にする
        extras = [
            {"zh": "你好世界。", "ja": "こんにちは, 世界。"},
            {"zh": "你好啊。", "ja": "やあ。"},
            {"zh": "你好吗？", "ja": "元気？"},
        ]
        return json.dumps({"ja": "こんにちは", "examples": extras})

    monkeypatch.setattr(ai, "complete", capture)
    r = client.post(
        "/api/ai/fill",
        json={
            "zh": "你好",
            "pinyin": "nǐhǎo",
            "ja": "こんにちは",
            "examples": [{"zh": "你好，老师。", "ja": "こんにちは, 先生。"}],
            "n": 2,
        },
        headers=auth,
    )
    assert r.status_code == 200, r.text
    assert seen["key"] == "test-xai-key"
    assert "你好" in seen["user"]
    assert "nǐhǎo" in seen["user"]
    assert "今の日本語訳: こんにちは" in seen["user"]
    assert "你好，老师。" in seen["user"]
    assert "新しい例文の数: 2" in seen["user"]
    assert len(r.json()["examples"]) == 2


def test_fill_drops_examples_without_hanzi(client, auth, monkeypatch):
    def mixed(_api_key, _messages, timeout=90.0, response_format=None):  # noqa: ARG001
        return json.dumps(
            {
                "ja": "トラ",
                "examples": [
                    {"zh": "hello", "ja": "無効"},
                    {"zh": "老虎很大。", "ja": "トラは大きい。"},
                    {"zh": "", "ja": "空"},
                ],
            }
        )

    monkeypatch.setattr(ai, "complete", mixed)
    r = client.post("/api/ai/fill", json={"zh": "老虎"}, headers=auth)
    assert r.status_code == 200
    assert [e["zh"] for e in r.json()["examples"]] == ["老虎很大。"]

def test_fill_ai_error_is_502(client, auth, monkeypatch):
    def boom(*_a, **_k):
        raise ai.AiError("AI への接続がタイムアウトしました")

    monkeypatch.setattr(ai, "complete", boom)
    r = client.post("/api/ai/fill", json={"zh": "你好"}, headers=auth)
    assert r.status_code == 502
    assert r.json()["detail"] == "AI への接続がタイムアウトしました"


def test_fill_bad_json_is_502(client, auth, monkeypatch):
    monkeypatch.setattr(ai, "complete", lambda *_a, **_k: "not-json")
    r = client.post("/api/ai/fill", json={"zh": "你好"}, headers=auth)
    assert r.status_code == 502
    assert "解析" in r.json()["detail"]


def test_fill_empty_examples_is_502(client, auth, monkeypatch):
    monkeypatch.setattr(ai, "complete", lambda *_a, **_k: json.dumps({"ja": "訳", "examples": []}))
    r = client.post("/api/ai/fill", json={"zh": "你好"}, headers=auth)
    assert r.status_code == 502
    assert "例文" in r.json()["detail"]


def test_fill_validation(client, auth, monkeypatch):
    monkeypatch.setattr(ai, "complete", _ok)
    assert client.post("/api/ai/fill", json={"zh": ""}, headers=auth).status_code == 422
    assert client.post("/api/ai/fill", json={"zh": "  "}, headers=auth).status_code == 422
    assert client.post("/api/ai/fill", json={"zh": "你好", "n": 0}, headers=auth).status_code == 422
    assert client.post("/api/ai/fill", json={"zh": "你好", "n": 9}, headers=auth).status_code == 422


def test_complete_maps_timeout(monkeypatch):
    def urlopen(*_a, **_k):
        raise TimeoutError("x")

    monkeypatch.setattr(ai.urllib.request, "urlopen", urlopen)
    with pytest.raises(ai.AiError, match="タイムアウト"):
        ai.complete("k", [{"role": "user", "content": "x"}])


def test_complete_maps_http_error(monkeypatch):
    def urlopen(*_a, **_k):
        raise ai.urllib.error.HTTPError(
            "https://api.x.ai/v1/chat/completions", 401, "Unauthorized", hdrs=None, fp=None
        )

    monkeypatch.setattr(ai.urllib.request, "urlopen", urlopen)
    with pytest.raises(ai.AiError, match="呼び出せませんでした"):
        ai.complete("k", [{"role": "user", "content": "x"}])



def test_fill_completes_incomplete_examples(client, auth, monkeypatch):
    def reply(_api_key, messages, timeout=90.0, response_format=None):  # noqa: ARG001
        assert "我想吃蛋糕。" in messages[1]["content"]
        assert "日本語訳を補完" in messages[1]["content"]
        return json.dumps(
            {
                "ja": "ケーキ",
                "completed": [
                    {"index": 0, "zh": "我想吃蛋糕。", "ja": "ケーキが食べたい。"},
                    # すでに訳がある 1 は上書きしない
                    {"index": 1, "zh": "这个蛋糕很好吃。", "ja": "上書きしようとする訳"},
                ],
                "examples": [
                    {"zh": "明天买蛋糕吧。", "ja": "明日ケーキを買おう。"},
                    {"zh": "蛋糕太甜了。", "ja": "ケーキは甘すぎる。"},
                    {"zh": "她做了蛋糕。", "ja": "彼女はケーキを作った。"},
                ],
            }
        )

    monkeypatch.setattr(ai, "complete", reply)
    r = client.post(
        "/api/ai/fill",
        json={
            "zh": "蛋糕",
            "examples": [
                {"zh": "我想吃蛋糕。", "ja": ""},
                {"zh": "这个蛋糕很好吃。", "ja": "このケーキはおいしい。", "pinyin": "keep-me"},
            ],
            "n": 3,
        },
        headers=auth,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ja"] == "ケーキ"
    assert len(body["completed"]) == 1
    c0 = body["completed"][0]
    assert c0["index"] == 0
    assert c0["zh"] == "我想吃蛋糕。"
    assert c0["ja"] == "ケーキが食べたい。"
    assert c0["pinyin"] == to_pinyin("我想吃蛋糕。", sentence=True)
    # 既存の訳とピンインは completed に出ない (上書きしない)
    assert all(c["index"] != 1 for c in body["completed"])
    assert [e["zh"] for e in body["examples"]] == ["明天买蛋糕吧。", "蛋糕太甜了。", "她做了蛋糕。"]


def test_fill_completes_ja_only_example(client, auth, monkeypatch):
    def reply(_api_key, _messages, timeout=90.0, response_format=None):  # noqa: ARG001
        return json.dumps(
            {
                "ja": "ケーキ",
                "completed": [{"index": 0, "zh": "我想吃蛋糕。", "ja": "ケーキが食べたい。"}],
                "examples": [{"zh": "蛋糕太甜了。", "ja": "ケーキは甘すぎる。"}],
            }
        )

    monkeypatch.setattr(ai, "complete", reply)
    r = client.post(
        "/api/ai/fill",
        json={"zh": "蛋糕", "examples": [{"zh": "", "ja": "ケーキが食べたい。"}], "n": 1},
        headers=auth,
    )
    assert r.status_code == 200, r.text
    c0 = r.json()["completed"][0]
    assert c0["index"] == 0
    assert c0["zh"] == "我想吃蛋糕。"
    assert c0["ja"] == "ケーキが食べたい。"
    assert c0["pinyin"] == to_pinyin("我想吃蛋糕。", sentence=True)


def test_fill_adds_pinyin_locally(client, auth, monkeypatch):
    def reply(_api_key, _messages, timeout=90.0, response_format=None):  # noqa: ARG001
        return json.dumps({"ja": "ケーキ", "completed": [], "examples": [{"zh": "蛋糕太甜了。", "ja": "甘い。"}]})

    monkeypatch.setattr(ai, "complete", reply)
    r = client.post(
        "/api/ai/fill",
        json={
            "zh": "蛋糕",
            "examples": [{"zh": "我想吃蛋糕。", "ja": "ケーキが食べたい。", "pinyin": ""}],
            "n": 1,
        },
        headers=auth,
    )
    assert r.status_code == 200, r.text
    c0 = r.json()["completed"][0]
    assert c0["index"] == 0
    assert c0["ja"] == "ケーキが食べたい。"
    assert c0["pinyin"] == to_pinyin("我想吃蛋糕。", sentence=True)


def test_fill_ok_when_only_completed(client, auth, monkeypatch):
    def reply(_api_key, _messages, timeout=90.0, response_format=None):  # noqa: ARG001
        return json.dumps({"ja": "ケーキ", "completed": [{"index": 0, "zh": "我想吃蛋糕。", "ja": "食べたい。"}], "examples": []})

    monkeypatch.setattr(ai, "complete", reply)
    r = client.post(
        "/api/ai/fill",
        json={"zh": "蛋糕", "examples": [{"zh": "我想吃蛋糕。"}], "n": 3},
        headers=auth,
    )
    assert r.status_code == 200
    assert r.json()["examples"] == []
    assert r.json()["completed"][0]["ja"] == "食べたい。"


def test_fill_clips_long_fields(client, auth, monkeypatch):
    long_zh = "蛋" * 600
    long_ja = "あ" * 1200
    word_ja = "い" * 600

    def reply(_api_key, _messages, timeout=90.0, response_format=None):  # noqa: ARG001
        return json.dumps({"ja": word_ja, "completed": [], "examples": [{"zh": long_zh, "ja": long_ja}]})

    monkeypatch.setattr(ai, "complete", reply)
    r = client.post("/api/ai/fill", json={"zh": "蛋糕", "n": 1}, headers=auth)
    assert r.status_code == 200
    body = r.json()
    assert body["ja"] == "い" * 500
    assert body["examples"][0]["zh"] == "蛋" * 500
    assert body["examples"][0]["ja"] == "あ" * 1000


def test_fill_request_body_shape(client, auth, monkeypatch):
    seen = {}

    class Resp:
        def read(self):
            content = json.dumps(
                {
                    "ja": "こんにちは",
                    "completed": [{"index": 0, "zh": "你好，老师。", "ja": "こんにちは, 先生。"}],
                    "examples": FAKE["examples"],
                }
            )
            return json.dumps({"choices": [{"message": {"content": content}}]}).encode()

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return None

    def urlopen(req, timeout=None):
        seen["url"] = req.full_url
        seen["body"] = json.loads(req.data.decode())
        seen["timeout"] = timeout
        return Resp()

    monkeypatch.setattr(ai.urllib.request, "urlopen", urlopen)
    r = client.post(
        "/api/ai/fill",
        json={"zh": "你好", "n": 3, "examples": [{"zh": "你好，老师。", "ja": ""}]},
        headers=auth,
    )
    assert r.status_code == 200, r.text
    b = seen["body"]
    assert seen["url"] == ai.XAI_URL
    assert b["model"] == "grok-4.7"
    assert b["reasoning_effort"] == "medium"
    assert "Authorization" not in json.dumps(b)
    rf = b["response_format"]
    assert rf["type"] == "json_schema"
    assert rf["json_schema"]["name"] == "word_fill"
    assert rf["json_schema"]["strict"] is True
    schema = rf["json_schema"]["schema"]
    assert schema["properties"]["examples"]["minItems"] == 3
    assert schema["properties"]["examples"]["maxItems"] == 3
    assert schema["properties"]["completed"]["maxItems"] == 1
    assert schema["properties"]["pos"]["enum"] == list(ai.POS_VALUES)
    assert "pos" in schema["required"]
    assert r.json()["completed"][0]["ja"] == "こんにちは, 先生。"


def test_complete_maps_oserror(monkeypatch):
    def urlopen(*_a, **_k):
        raise OSError("connection reset")

    monkeypatch.setattr(ai.urllib.request, "urlopen", urlopen)
    with pytest.raises(ai.AiError, match="接続できませんでした"):
        ai.complete("k", [{"role": "user", "content": "x"}])


def test_complete_maps_http_exception(monkeypatch):
    def urlopen(*_a, **_k):
        raise ai.http.client.RemoteDisconnected("closed")

    monkeypatch.setattr(ai.urllib.request, "urlopen", urlopen)
    with pytest.raises(ai.AiError, match="接続できませんでした"):
        ai.complete("k", [{"role": "user", "content": "x"}])


def test_complete_http_error_logs_status_only(monkeypatch, caplog):
    import io
    import logging

    def urlopen(*_a, **_k):
        fp = io.BytesIO(b"secret-error-body-should-not-be-logged")
        raise ai.urllib.error.HTTPError(
            "https://api.x.ai/v1/chat/completions", 401, "Unauthorized", hdrs=None, fp=fp
        )

    monkeypatch.setattr(ai.urllib.request, "urlopen", urlopen)
    with caplog.at_level(logging.WARNING, logger="chilingo"):
        with pytest.raises(ai.AiError, match="呼び出せませんでした"):
            ai.complete("k", [{"role": "user", "content": "x"}])
    text = "\n".join(r.getMessage() for r in caplog.records)
    assert "401" in text
    assert "secret-error-body-should-not-be-logged" not in text


def test_fill_ja_mode_success(client, auth, monkeypatch):
    seen = {}

    def reply(api_key, messages, timeout=90.0, response_format=None):  # noqa: ARG001
        seen["key"] = api_key
        seen["user"] = messages[1]["content"]
        seen["system"] = messages[0]["content"]
        seen["format"] = response_format
        return json.dumps({"ja": "ケーキ"})

    monkeypatch.setattr(ai, "complete", reply)
    r = client.post("/api/ai/fill", json={"zh": "蛋糕", "mode": "ja"}, headers=auth)
    assert r.status_code == 200, r.text
    assert r.json() == {"ja": "ケーキ"}
    assert "examples" not in r.json() and "completed" not in r.json()
    assert seen["key"] == "test-xai-key"
    assert "単語" in seen["user"] and "蛋糕" in seen["user"]
    assert seen["format"]["type"] == "json_schema"
    assert seen["format"]["json_schema"]["name"] == "ja_only"


def test_fill_ja_mode_sentence(client, auth, monkeypatch):
    def reply(_api_key, messages, timeout=90.0, response_format=None):  # noqa: ARG001
        assert "例文" in messages[1]["content"]
        return json.dumps({"ja": "ケーキが食べたい。"})

    monkeypatch.setattr(ai, "complete", reply)
    r = client.post(
        "/api/ai/fill",
        json={"zh": "我想吃蛋糕。", "mode": "ja", "sentence": True},
        headers=auth,
    )
    assert r.status_code == 200, r.text
    assert r.json() == {"ja": "ケーキが食べたい。"}


def test_fill_ja_mode_needs_token(client):
    assert client.post("/api/ai/fill", json={"zh": "蛋糕", "mode": "ja"}).status_code == 401


def test_fill_ja_mode_no_key(tmp_path):
    s = Settings(data_dir=tmp_path, token=TOKEN, seed_url="", static_dir=tmp_path, xai_api_key="")
    with TestClient(create_app(s)) as c:
        r = c.post("/api/ai/fill", json={"zh": "蛋糕", "mode": "ja"}, headers={"Authorization": f"Bearer {TOKEN}"})
        assert r.status_code == 503


def test_fill_ja_mode_empty_zh(client, auth, monkeypatch):
    monkeypatch.setattr(ai, "complete", lambda *_a, **_k: json.dumps({"ja": "x"}))
    assert client.post("/api/ai/fill", json={"zh": "  ", "mode": "ja"}, headers=auth).status_code == 422
    assert client.post("/api/ai/fill", json={"zh": "", "mode": "ja"}, headers=auth).status_code == 422


def test_fill_ja_mode_error_is_502(client, auth, monkeypatch):
    def boom(*_a, **_k):
        raise ai.AiError("AI への接続がタイムアウトしました")

    monkeypatch.setattr(ai, "complete", boom)
    r = client.post("/api/ai/fill", json={"zh": "蛋糕", "mode": "ja"}, headers=auth)
    assert r.status_code == 502
    assert r.json()["detail"] == "AI への接続がタイムアウトしました"


def test_fill_ja_mode_clips(client, auth, monkeypatch):
    monkeypatch.setattr(ai, "complete", lambda *_a, **_k: json.dumps({"ja": "あ" * 600}))
    r = client.post("/api/ai/fill", json={"zh": "蛋糕", "mode": "ja"}, headers=auth)
    assert r.status_code == 200
    assert r.json()["ja"] == "あ" * 500

    monkeypatch.setattr(ai, "complete", lambda *_a, **_k: json.dumps({"ja": "い" * 1200}))
    r = client.post("/api/ai/fill", json={"zh": "我想吃蛋糕。", "mode": "ja", "sentence": True}, headers=auth)
    assert r.status_code == 200
    assert r.json()["ja"] == "い" * 1000


def test_fill_ja_mode_request_body_shape(client, auth, monkeypatch):
    seen = {}

    class Resp:
        def read(self):
            return json.dumps({"choices": [{"message": {"content": json.dumps({"ja": "ケーキ"})}}]}).encode()

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return None

    def urlopen(req, timeout=None):
        seen["url"] = req.full_url
        seen["body"] = json.loads(req.data.decode())
        return Resp()

    monkeypatch.setattr(ai.urllib.request, "urlopen", urlopen)
    r = client.post("/api/ai/fill", json={"zh": "蛋糕", "mode": "ja"}, headers=auth)
    assert r.status_code == 200, r.text
    b = seen["body"]
    assert seen["url"] == ai.XAI_URL
    assert b["model"] == "grok-4.7"
    assert b["reasoning_effort"] == "medium"
    assert b["response_format"]["type"] == "json_schema"
    assert b["response_format"]["json_schema"]["name"] == "ja_only"
    assert b["response_format"]["json_schema"]["strict"] is True
    assert r.json() == {"ja": "ケーキ"}



def test_fill_returns_pos(client, auth, monkeypatch):
    def reply(_api_key, _messages, timeout=90.0, response_format=None):  # noqa: ARG001
        return json.dumps({
            "ja": "ケーキ",
            "pos": "名詞",
            "completed": [],
            "examples": [{"zh": "我想吃蛋糕。", "ja": "ケーキが食べたい"}],
        })

    monkeypatch.setattr(ai, "complete", reply)
    r = client.post("/api/ai/fill", json={"zh": "蛋糕", "n": 1}, headers=auth)
    assert r.status_code == 200, r.text
    assert r.json()["pos"] == "名詞"
    assert r.json()["ja"] == "ケーキ"


def test_fill_drops_invalid_or_missing_pos(client, auth, monkeypatch):
    def bad(_api_key, _messages, timeout=90.0, response_format=None):  # noqa: ARG001
        return json.dumps({
            "ja": "ケーキ",
            "pos": "noun",
            "completed": [],
            "examples": [{"zh": "我想吃蛋糕。", "ja": "ケーキが食べたい"}],
        })

    monkeypatch.setattr(ai, "complete", bad)
    r = client.post("/api/ai/fill", json={"zh": "蛋糕", "n": 1}, headers=auth)
    assert r.status_code == 200, r.text
    assert r.json()["pos"] is None

    def missing(_api_key, _messages, timeout=90.0, response_format=None):  # noqa: ARG001
        return json.dumps({
            "ja": "ケーキ",
            "examples": [{"zh": "我想吃蛋糕。", "ja": "ケーキが食べたい"}],
        })

    monkeypatch.setattr(ai, "complete", missing)
    r = client.post("/api/ai/fill", json={"zh": "蛋糕", "n": 1}, headers=auth)
    assert r.status_code == 200, r.text
    assert r.json()["pos"] is None


def test_fill_user_message_asks_for_pos(client, auth, monkeypatch):
    seen = {}

    def capture(_api_key, messages, timeout=90.0, response_format=None):  # noqa: ARG001
        seen["user"] = messages[1]["content"]
        seen["system"] = messages[0]["content"]
        return json.dumps({
            "ja": "こんにちは",
            "pos": "感嘆詞",
            "examples": [{"zh": "你好！", "ja": "やあ！"}],
        })

    monkeypatch.setattr(ai, "complete", capture)
    r = client.post("/api/ai/fill", json={"zh": "你好", "n": 1}, headers=auth)
    assert r.status_code == 200, r.text
    assert r.json()["pos"] == "感嘆詞"
    assert "pos に" in seen["user"]
    assert "構文" in seen["system"]
    assert "虽然" in seen["system"]
