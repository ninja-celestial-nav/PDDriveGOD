"""背景任務：單執行緒佇列、進度回報、取消、SSE 事件推送。"""
from __future__ import annotations

import asyncio
import json
import threading
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

from .models import MODELS
from .pose import Cancelled, Ctx

EXECUTOR = ThreadPoolExecutor(max_workers=1)  # YOLO 佔用 CPU/GPU，排隊執行較穩定
JOBS: dict[str, dict] = {}
_LOCK = threading.Lock()
_CANCEL: set[str] = set()


def new_job(kind: str, video_id: str | None, ranges: dict[str, tuple[float, float]]) -> dict:
    job = {"id": uuid.uuid4().hex[:12], "type": kind, "video_id": video_id, "status": "queued",
           "stage": "queued", "progress": 0.0, "message": "排隊中 …", "result": None, "error": None,
           "created": time.time(), "version": 0, "_ranges": ranges}
    with _LOCK:
        JOBS[job["id"]] = job
    return job


def update(job: dict, **kw) -> None:
    with _LOCK:
        job.update(kw)
        job["version"] += 1


def public(job: dict) -> dict:
    return {k: v for k, v in job.items() if not k.startswith("_")} | {"model": MODELS.status}


def ctx_for(job: dict) -> Ctx:
    ranges = job["_ranges"]

    def cb(stage: str, frac: float, msg: str) -> None:
        if stage == "model" and job["stage"] not in ("queued", "model"):
            update(job, message=msg)  # 中途載入其他模型：只更新訊息，進度不倒退
            return
        a, b = ranges.get(stage, (job["progress"], job["progress"]))
        update(job, stage=stage, progress=max(job["progress"], round(a + (b - a) * frac, 4)), message=msg)

    return Ctx(cb=cb, is_cancelled=lambda: job["id"] in _CANCEL)


def cancel(job_id: str) -> bool:
    job = JOBS.get(job_id)
    if not job or job["status"] in ("done", "error", "cancelled"):
        return False
    _CANCEL.add(job_id)
    if job["status"] == "queued":
        update(job, status="cancelled", message="已取消")
    return True


def submit(job: dict, fn: Callable[[dict, Ctx], dict]) -> dict:
    def run():
        if job["id"] in _CANCEL:
            update(job, status="cancelled", message="已取消")
            return
        update(job, status="running", message="開始處理 …")
        try:
            result = fn(job, ctx_for(job))
            update(job, status="done", progress=1.0, stage="done", message="完成", result=result)
        except Cancelled:
            update(job, status="cancelled", message="已取消")
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            update(job, status="error", error=str(e), message=f"失敗：{e}")
        finally:
            _CANCEL.discard(job["id"])

    EXECUTOR.submit(run)
    return job


async def event_stream(job_id: str):
    """Server-Sent Events：狀態有變化才推送，結束時關閉。"""
    last = -1
    idle = 0.0
    while True:
        job = JOBS.get(job_id)
        if job is None:
            yield "event: error\ndata: {\"error\": \"找不到任務\"}\n\n"
            return
        if job["version"] != last:
            last = job["version"]
            idle = 0.0
            yield f"data: {json.dumps(public(job), ensure_ascii=False)}\n\n"
            if job["status"] in ("done", "error", "cancelled"):
                return
        else:
            idle += 0.25
            if idle >= 1.5:  # keep-alive（前端用來判斷 SSE 是否被代理緩衝）
                idle = 0.0
                yield "event: ping\ndata: {}\n\n"
        await asyncio.sleep(0.25)
