import json
import os
import secrets
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from flask import Flask, abort, render_template, request, session

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ["SECRET_KEY"],
    DATABASE=Path.home() / "typing.sqlite3",
    SESSION_COOKIE_SAMESITE="Strict",
    MAX_CONTENT_LENGTH=8192,
)

WORDS = [
    ("千本桜", "senbonzakura"), ("メルト", "meruto"),
    ("みっくみくにしてあげる", "mikkumikunisiteageru"),
    ("ワールドイズマイン", "wa-rudoizumain"), ("ロキ", "roki"),
    ("マトリョシカ", "matoryosika"), ("ローリンガール", "ro-ringa-ru"),
    ("夜咄ディセイブ", "yobanasidiseibu"), ("ダブルラリアット", "dabururariatto"),
    ("天ノ弱", "amanozyaku"), ("モザイクロール", "mozaikuro-ru"),
    ("ハッピーシンセサイザ", "happi-sinsesaiza"), ("テレキャスタービーボーイ", "terekyasuta-bi-bo-i"),
    ("うぽつ", "upotu"), ("わこつ", "wakotu"), ("弾幕注意", "danmakutyuui"),
    ("ここすき", "kokosuki"), ("神調教", "kamityoukyou"),
    ("歌ってみた", "utattemita"), ("踊ってみた", "odottemita"),
    ("演奏してみた", "ensousitemita"), ("職人さんありがとう", "syokuninsanarigatou"),
    ("もっと評価されるべき", "mottohyoukasarerubeki"), ("草不可避", "kusafukahi"),
    ("ネギを振る", "negiwohuru"), ("驚異の中毒性", "kyouinotyuudokusei"),
]


def database():
    db = sqlite3.connect(app.config["DATABASE"])
    db.execute("""CREATE TABLE IF NOT EXISTS games (
        id TEXT PRIMARY KEY, name TEXT, started REAL, words TEXT, score INTEGER
    )""")
    db.execute("CREATE INDEX IF NOT EXISTS scores ON games(score)")
    return db


@app.get("/ping")
def ping():
    return dict(status="ok", version=os.getenv("APP_VERSION", ""))


@app.get("/")
def index():
    return render_template("index.html")


def field(key):
    data = request.get_json()
    if not isinstance(data, dict) or not isinstance(data.get(key), str):
        abort(400)
    return data[key]


@app.post("/start")
def start():
    name = field("name").strip()
    if not name or len(name) > 16 or not name.isprintable():
        abort(400)
    game = secrets.token_hex(16)
    words = secrets.SystemRandom().sample(WORDS, len(WORDS))
    now = time.time()
    with closing(database()) as db, db:
        db.execute("DELETE FROM games WHERE score IS NULL AND started < ?", (now - 60,))
        db.execute("INSERT INTO games VALUES (?, ?, ?, ?, NULL)",
                   (game, name, now, json.dumps(words)))
    session["game"] = game
    return dict(words=words, game=game)


@app.post("/finish")
def finish():
    if "game" not in session:
        abort(401)
    if field("game") != session["game"]:
        abort(403)
    keys = field("keys")
    if len(keys) > 3000 or any(k not in "abcdefghijklmnopqrstuvwxyz-" for k in keys):
        abort(400)
    with closing(database()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT started, words, score FROM games WHERE id = ?",
                         (session["game"],)).fetchone()
        if not row:
            abort(404)
        started, words, score = row
        if score is not None or not 30 <= time.time() - started <= 40:
            abort(409)
        target = "".join(word for _, word in json.loads(words))
        correct = 0
        for key in keys:
            if key == target[correct % len(target)]:
                correct += 1
        accuracy = correct / max(len(keys), 1)
        score = round(correct * 2 * accuracy)
        db.execute("UPDATE games SET score = ? WHERE id = ?", (score, session["game"]))
        rank = db.execute("SELECT count(*) + 1 FROM games WHERE score > ?", (score,)).fetchone()[0]
        total = db.execute("SELECT count(score) FROM games").fetchone()[0]
    session.clear()
    return dict(score=score, rank=rank, total=total, speed=correct * 2,
                accuracy=round(accuracy * 100, 1))


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8080)
