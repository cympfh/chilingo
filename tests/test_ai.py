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


def _ok(_api_key, _messages, timeout=90.0):  # noqa: ARG001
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

    def capture(api_key, messages, timeout=90.0):  # noqa: ARG001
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
    assert "例文の数: 2" in seen["user"]
    assert len(r.json()["examples"]) == 2


def test_fill_drops_examples_without_hanzi(client, auth, monkeypatch):
    def mixed(_api_key, _messages, timeout=90.0):  # noqa: ARG001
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
