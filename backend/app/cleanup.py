"""暫存清理：刪除超過保留天數的上傳影片、快取與比較影片（歷史紀錄保留）。"""
from __future__ import annotations

import shutil
import threading
import time
from pathlib import Path

from . import config


def _size(p: Path) -> int:
    if p.is_file():
        return p.stat().st_size
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())


def usage() -> dict:
    return {
        "uploads_mb": round(_size(config.UPLOAD_DIR) / 1e6, 1) if config.UPLOAD_DIR.exists() else 0,
        "history_mb": round(_size(config.HISTORY_DIR) / 1e6, 1) if config.HISTORY_DIR.exists() else 0,
        "compare_mb": round(_size(config.COMPARE_DIR) / 1e6, 1) if config.COMPARE_DIR.exists() else 0,
        "retention_days": config.RETENTION_DAYS,
    }


def cleanup(max_age_days: float | None = None, keep: set[str] | None = None) -> dict:
    """刪除 mtime 早於 max_age_days 的上傳資料夾；keep 內的影片 ID 不刪（例如正在處理中）。"""
    age = (config.RETENTION_DAYS if max_age_days is None else max_age_days) * 86400
    now = time.time()
    removed, freed = 0, 0
    for root, ttl in ((config.UPLOAD_DIR, age), (config.COMPARE_DIR, min(age, 86400))):
        if not root.exists():
            continue
        for d in root.iterdir():
            if keep and d.name in keep:
                continue
            try:
                mtime = max([d.stat().st_mtime] + [f.stat().st_mtime for f in d.rglob("*")] if d.is_dir()
                            else [d.stat().st_mtime])
                if now - mtime >= ttl:
                    freed += _size(d)
                    shutil.rmtree(d) if d.is_dir() else d.unlink()
                    removed += 1
            except FileNotFoundError:
                continue
    return {"removed": removed, "freed_mb": round(freed / 1e6, 1)}


def start_background(active: callable, interval_s: float = 6 * 3600) -> None:
    def loop():
        while True:
            try:
                cleanup(keep=active())
            except Exception:  # noqa: BLE001
                pass
            time.sleep(interval_s)

    threading.Thread(target=loop, daemon=True, name="cleanup").start()
