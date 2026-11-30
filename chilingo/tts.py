"""gTTS で中国語の音声を作り, ディスクにキャッシュする."""

import hashlib
import os
import threading
from pathlib import Path

_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()


def _lock_for(key: str) -> threading.Lock:
    with _locks_guard:
        return _locks.setdefault(key, threading.Lock())


def audio_path(cache_dir: Path, text: str) -> Path:
    return cache_dir / f"{hashlib.md5(text.encode()).hexdigest()}.mp3"


def synthesize(cache_dir: Path, text: str) -> Path:
    path = audio_path(cache_dir, text)
    if path.exists():
        return path
    with _lock_for(path.name):
        if path.exists():
            return path
        from gtts import gTTS

        cache_dir.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(f".{os.getpid()}.tmp")
        gTTS(text, lang="zh-cn").save(str(tmp))
        tmp.replace(path)
    return path
