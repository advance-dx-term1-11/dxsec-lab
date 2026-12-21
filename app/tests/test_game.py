import importlib
import secrets
import pytest


@pytest.fixture
def game(tmp_path, monkeypatch):
    monkeypatch.setenv("SECRET_KEY", secrets.token_hex())
    module = importlib.import_module("app")
    monkeypatch.setitem(module.app.config, "DATABASE", tmp_path / "games.db")
    clock = [1000]
    monkeypatch.setattr(module.time, "time", lambda: clock[0])
    return module.app.test_client(), clock


def test_public(game, monkeypatch):
    client, _ = game
    monkeypatch.setenv("APP_VERSION", "v1")
    assert client.get("/ping").json == {"status": "ok", "version": "v1"}
    assert client.get("/", base_url="https://preview.example").status_code == 200
    for name in (" ", "あ" * 17):
        assert client.post("/start", json={"name": name}).status_code == 400


def test_session_and_deadline(game):
    client, clock = game
    other = client.application.test_client()
    data = client.post("/start", json={"name": "あ"}).json
    body = {"game": data["game"], "keys": ""}
    assert other.post("/finish", json=body).status_code == 401
    other.post("/start", json={"name": "あ"})
    assert other.post("/finish", json=body).status_code == 403
    assert client.post("/finish", json=body).status_code == 409
    clock[0] += 41
    assert client.post("/finish", json=body).status_code == 409


def test_ranking(game):
    client, clock = game
    for total, mistakes, expected, rank in [(1, 0, 8, 1), (2, 4, 4, 2), (3, 0, 8, 1)]:
        data = client.post("/start", json={"name": "猫"}).json
        keys = "-" * mistakes + "".join(w for _, w in data["words"])[:4]
        clock[0] += 30
        body = {"keys": keys, "game": data["game"], "score": 999}
        result = client.post("/finish", json=body).json
        assert result["score"] == expected
        assert (result["rank"], result["total"]) == (rank, total)
        assert client.post("/finish", json=body).status_code == 401
