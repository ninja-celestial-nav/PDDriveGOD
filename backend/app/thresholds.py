"""載入評分門檻設定檔（thresholds.json）。"""
from __future__ import annotations

import json
from functools import lru_cache

from . import config


@lru_cache(maxsize=1)
def load() -> dict:
    with open(config.THRESHOLDS_FILE, encoding="utf-8") as f:
        return json.load(f)


def reload() -> dict:
    load.cache_clear()
    return load()
