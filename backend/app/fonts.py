"""尋找可顯示繁體中文的字型（系統字型優先，找不到時下載 Noto Sans TC）。"""
from __future__ import annotations

import glob
import os
import subprocess
import threading
import urllib.request
from functools import lru_cache
from pathlib import Path
from typing import Optional

from . import config

CANDIDATES = [
    # macOS
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/Library/Fonts/Arial Unicode.ttf",
    # Windows
    "C:/Windows/Fonts/msjhbd.ttc",
    "C:/Windows/Fonts/msjh.ttc",
    "C:/Windows/Fonts/mingliu.ttc",
    # Linux
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
]
DOWNLOAD_URL = "https://github.com/google/fonts/raw/main/ofl/notosanstc/NotoSansTC%5Bwght%5D.ttf"
_lock = threading.Lock()


def _fc_match() -> Optional[str]:
    try:
        out = subprocess.run(["fc-match", "-f", "%{file}", "sans:lang=zh-tw"], capture_output=True,
                             text=True, timeout=5).stdout.strip()
        if out and Path(out).exists() and any(k in out.lower() for k in ("cjk", "tc", "hei", "ming", "wqy", "han")):
            return out
    except Exception:  # noqa: BLE001
        pass
    return None


@lru_cache(maxsize=1)
def find_font() -> Optional[str]:
    env = os.environ.get("PBD_FONT")
    if env and Path(env).exists():
        return env
    for c in CANDIDATES:
        if Path(c).exists():
            return c
    local = sorted(glob.glob(str(config.FONTS_DIR / "*.tt*")) + glob.glob(str(config.FONTS_DIR / "*.otf")))
    if local:
        return local[0]
    fc = _fc_match()
    if fc:
        return fc
    with _lock:
        try:
            config.FONTS_DIR.mkdir(parents=True, exist_ok=True)
            dest = config.FONTS_DIR / "NotoSansTC.ttf"
            tmp = dest.with_suffix(".part")
            urllib.request.urlretrieve(DOWNLOAD_URL, tmp)
            tmp.replace(dest)
            return str(dest)
        except Exception:  # noqa: BLE001 — 離線時退回英文標註
            return None
