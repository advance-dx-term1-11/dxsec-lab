"""Use the project's Python for local commands on older Linux hosts."""
import os
from pathlib import Path
import sys


def ensure_python(*command):
    if sys.version_info >= (3, 11):
        return
    python = Path(__file__).resolve().parents[1] / '.venv/bin/python3'
    if not python.is_file() or Path(sys.prefix) == python.parent.parent:
        raise RuntimeError('Pillow 13 には Python 3.11 以上が必要です。app/README.md を参照してください。')
    os.execv(python, [str(python), *command, *sys.argv[1:]])
