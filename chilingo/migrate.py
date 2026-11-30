"""v1 の単語帳 (TOML) や, エクスポートした JSON を DB に取り込む.

    uv run python -m chilingo.migrate                 # v1 の Dropbox から取り込む
    uv run python -m chilingo.migrate words.json      # ファイルから取り込む
    uv run python -m chilingo.migrate --replace FILE  # 全部消してから取り込む
"""

import argparse
import json
import urllib.request
from pathlib import Path

from . import transfer
from .config import V1_DROPBOX_URL, load_settings
from .db import DB


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="python -m chilingo.migrate", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("source", nargs="?", default=V1_DROPBOX_URL, help="URL かファイルのパス (省略時は v1 の Dropbox)")
    p.add_argument("--replace", action="store_true", help="既存の単語を全部消してから取り込む")
    args = p.parse_args(argv)

    if args.source.startswith(("http://", "https://")):
        with urllib.request.urlopen(args.source, timeout=30) as r:  # noqa: S310
            raw = r.read()
    else:
        raw = Path(args.source).read_bytes()

    settings = load_settings()
    db = DB(settings.db_path)
    res = transfer.import_words(db, transfer.parse(raw), mode="replace" if args.replace else "merge")
    print(json.dumps({"db": str(settings.db_path), **res}, ensure_ascii=False))


if __name__ == "__main__":
    main()
