"""分析歷史紀錄（SQLite，標準函式庫，無需額外安裝）。"""
from __future__ import annotations

import json
import shutil
import sqlite3
import threading
import time
from pathlib import Path
from typing import Optional

import numpy as np

from . import config

_LOCK = threading.Lock()


def _conn() -> sqlite3.Connection:
    c = sqlite3.connect(config.HISTORY_DB)
    c.row_factory = sqlite3.Row
    c.execute("""CREATE TABLE IF NOT EXISTS analyses (
        id TEXT PRIMARY KEY, created REAL, filename TEXT, handedness TEXT, view TEXT, quality TEXT,
        total REAL, consistency REAL, n_shots INTEGER, metric_scores TEXT, result TEXT,
        is_demo INTEGER DEFAULT 0, note TEXT DEFAULT '')""")
    return c


def save(hid: str, result: dict, filename: str, video: Path, kps: np.ndarray, fps: float) -> None:
    config.HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy(video, config.HISTORY_DIR / f"{hid}.mp4")
    np.savez_compressed(config.HISTORY_DIR / f"{hid}.npz", kps=kps.astype(np.float32), fps=np.array(fps))
    scores = {m["key"]: m["score"] for m in result["metrics"]}
    with _LOCK, _conn() as c:
        c.execute("INSERT OR REPLACE INTO analyses (id, created, filename, handedness, view, quality, total,"
                  " consistency, n_shots, metric_scores, result) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                  (hid, time.time(), filename, result["handedness"], result["view"], result.get("quality"),
                   result["total_score"], result.get("consistency"), len(result.get("shots", [])) or 1,
                   json.dumps(scores), json.dumps(result, ensure_ascii=False)))


def _row(r: sqlite3.Row, full: bool = False) -> dict:
    d = {"id": r["id"], "created": r["created"], "filename": r["filename"], "handedness": r["handedness"],
         "view": r["view"], "quality": r["quality"], "total_score": r["total"], "consistency": r["consistency"],
         "n_shots": r["n_shots"], "metric_scores": json.loads(r["metric_scores"]), "is_demo": bool(r["is_demo"]),
         "note": r["note"], "video_url": f"/api/history/{r['id']}/video"}
    if full:
        d["result"] = json.loads(r["result"])
    return d


def list_all() -> list[dict]:
    with _conn() as c:
        return [_row(r) for r in c.execute("SELECT * FROM analyses ORDER BY created ASC")]


def get(hid: str) -> Optional[dict]:
    with _conn() as c:
        r = c.execute("SELECT * FROM analyses WHERE id=?", (hid,)).fetchone()
        return _row(r, full=True) if r else None


def load_pose(hid: str) -> tuple[np.ndarray, float]:
    d = np.load(config.HISTORY_DIR / f"{hid}.npz")
    return d["kps"], float(d["fps"])


def update(hid: str, is_demo: Optional[bool] = None, note: Optional[str] = None) -> Optional[dict]:
    with _LOCK, _conn() as c:
        if is_demo is not None:
            if is_demo:
                c.execute("UPDATE analyses SET is_demo=0")
            c.execute("UPDATE analyses SET is_demo=? WHERE id=?", (int(is_demo), hid))
        if note is not None:
            c.execute("UPDATE analyses SET note=? WHERE id=?", (note[:200], hid))
    return get(hid)


def delete(hid: str) -> bool:
    with _LOCK, _conn() as c:
        n = c.execute("DELETE FROM analyses WHERE id=?", (hid,)).rowcount
    for ext in ("mp4", "npz"):
        (config.HISTORY_DIR / f"{hid}.{ext}").unlink(missing_ok=True)
    return n > 0
