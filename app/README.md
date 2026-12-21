# 設備点検台帳

Pillow 13 のため Python 3.11 以上を使用します。CI と同じ Python 3.12 を使う場合、リポジトリのルートで次を実行します。

```sh
python3.12 -m venv .venv
.venv/bin/python3 -m pip install -r app/requirements.txt
./scripts/check.sh
cd app && ../.venv/bin/python3 app.py
```

標準の Python が 3.11 未満の環境では、直接起動した app.py と pytest はリポジトリ直下の .venv を使って同じ引数で再起動します。
