"""FastAPI 入口：上傳、擊球切段、分析、歷史紀錄、對照、暫存管理。"""
from __future__ import annotations

import asyncio
import shutil
import threading
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal, Optional

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import auth, biomech, cleanup, compare, config, history, jobs, shots, thresholds
from .models import MODELS
from .pose import Ctx, PoseTrack, clean_keypoints, full_track, probe_video, refine_segments
from .video import normalize_video, render_annotated

@asynccontextmanager
async def lifespan(_app):
    cleanup.start_background(_active_videos)
    yield


app = FastAPI(title="匹克球正手抽球 AI 分析", version="2.0.0", lifespan=lifespan)
app.middleware("http")(auth.middleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_methods=["*"],
    allow_headers=["*"],
)

Handedness = Literal["right", "left"]
View = Literal["side", "oblique"]
Quality = Literal["fast", "accurate"]
POSE_LOCKS: dict[str, threading.Lock] = {}


def _active_videos() -> set[str]:
    return {j["video_id"] for j in jobs.JOBS.values() if j["status"] in ("queued", "running") and j["video_id"]}


# --------------------------------------------------------------------------- #
# 工具
# --------------------------------------------------------------------------- #
def video_dir(video_id: str) -> Path:
    if not video_id.isalnum():
        raise HTTPException(400, "無效的影片 ID")
    d = config.UPLOAD_DIR / video_id
    if not (d / "video.mp4").exists():
        raise HTTPException(404, "找不到影片（可能已被自動清理），請重新上傳")
    return d


def _two_stage(d: Path, quality: str) -> bool:
    return quality == "accurate" and probe_video(d / "video.mp4")["duration"] > config.TWO_STAGE_MIN_S


def coarse_pose(d: Path, quality: str, ctx: Ctx) -> PoseTrack:
    """第 1 階段（整段）。快速模式或長影片用快速模型；短影片 + 精準模式直接整段用精準模型。"""
    model = config.POSE_MODELS["fast"] if (quality == "fast" or _two_stage(d, quality)) else config.POSE_MODELS["accurate"]
    cache = d / f"pose_full_{Path(model).stem}.npz"
    with POSE_LOCKS.setdefault(d.name, threading.Lock()):
        if cache.exists():
            return PoseTrack.load(cache)
        label = "快速模型" if model == config.POSE_MODELS["fast"] else "精準模型"
        t = full_track(d / "video.mp4", model, ctx, label=label)
        t.save(cache)
        return t


def fine_pose(d: Path, coarse: PoseTrack, contacts: list[int], ctx: Ctx) -> PoseTrack:
    """第 2 階段：精準模型只跑每次擊球前後 SEGMENT_PAD_S 秒，與第 1 階段合併。"""
    model = config.POSE_MODELS["accurate"]
    cache = d / f"pose_seg_{Path(model).stem}.npz"
    pad = int(round(config.SEGMENT_PAD_S * coarse.fps))
    with POSE_LOCKS.setdefault(d.name, threading.Lock()):
        old = PoseTrack.load(cache) if cache.exists() else None
        ctx.stage_override = "pose2"
        fine = refine_segments(d / "video.mp4", coarse, [(c - pad, c + pad) for c in contacts], model, old, ctx)
        ctx.stage_override = None
        fine.save(cache)
    return coarse.merged_with(fine)


# --------------------------------------------------------------------------- #
# 基本
# --------------------------------------------------------------------------- #
@app.get("/api/health")
def health():
    return {"ok": True, "model": MODELS.info(), "fake_pose": config.FAKE_POSE,
            "thresholds_version": thresholds.load().get("version")}


class LoginReq(BaseModel):
    password: str = Field(max_length=200)


@app.get("/api/auth/status")
def auth_status(request: Request):
    return {"required": auth.enabled(), "ok": (not auth.enabled()) or auth.check_token(auth.request_token(request))}


@app.post("/api/auth/login")
async def auth_login(req: LoginReq):
    token = await auth.login(req.password)
    if token is None:
        raise HTTPException(401, "密碼錯誤")
    resp = JSONResponse({"ok": True, "token": token})
    if token:
        resp.set_cookie("pbd_token", token, httponly=True, samesite="lax", max_age=30 * 86400)
    return resp


@app.get("/api/model/status")
def model_status():
    return MODELS.info()


@app.post("/api/upload")
async def upload(file: UploadFile = File(...)):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in config.ALLOWED_EXTS:
        raise HTTPException(400, "僅支援 .mp4 或 .mov 影片")
    vid = uuid.uuid4().hex[:16]
    d = config.UPLOAD_DIR / vid
    d.mkdir(parents=True)
    raw = d / f"original{ext}"
    size = 0
    with open(raw, "wb") as f:
        while chunk := await file.read(1 << 20):
            size += len(chunk)
            if size > config.MAX_UPLOAD_MB * 1024 * 1024:
                f.close()
                shutil.rmtree(d, ignore_errors=True)
                raise HTTPException(413, f"影片超過 {config.MAX_UPLOAD_MB} MB 上限")
            f.write(chunk)
    try:
        info = await asyncio.to_thread(normalize_video, raw, d / "video.mp4")
    except Exception as e:  # noqa: BLE001
        shutil.rmtree(d, ignore_errors=True)
        raise HTTPException(400, str(e)) from e
    raw.unlink(missing_ok=True)  # 只保留轉檔後的版本，節省空間
    if info["frame_count"] < 10:
        shutil.rmtree(d, ignore_errors=True)
        raise HTTPException(400, "影片太短，至少需要約 1 秒")
    (d / "filename.txt").write_text(file.filename or "video", encoding="utf-8")
    return {"video_id": vid, "filename": file.filename, "preview_url": f"/api/videos/{vid}/preview",
            "two_stage": info["duration"] > config.TWO_STAGE_MIN_S, **info}


@app.get("/api/videos/{video_id}/preview")
def preview(video_id: str):
    return FileResponse(video_dir(video_id) / "video.mp4", media_type="video/mp4")


# --------------------------------------------------------------------------- #
# 擊球切段（自動偵測）
# --------------------------------------------------------------------------- #
class ShotsReq(BaseModel):
    handedness: Handedness = "right"
    quality: Quality = "accurate"


@app.post("/api/videos/{video_id}/shots")
def detect_shots(video_id: str, req: ShotsReq):
    d = video_dir(video_id)
    job = jobs.new_job("shots", video_id, {"model": (0, 0.08), "pose": (0.08, 0.85), "shots": (0.85, 1.0)})

    def work(job, ctx: Ctx):
        coarse = coarse_pose(d, req.quality, ctx)
        kps, _ = clean_keypoints(coarse.keypoints, coarse.fps)
        found = shots.detect_shots(d / "video.mp4", kps, coarse.fps, req.handedness, ctx)
        if not found:
            raise ValueError("偵測不到揮拍動作，請手動選擇擊球幀")
        return {"shots": found, "fps": coarse.fps, "frame_count": len(kps)}

    return jobs.public(jobs.submit(job, work))


# 相容 v1：單一擊球幀自動偵測
@app.post("/api/videos/{video_id}/detect")
def detect(video_id: str, req: ShotsReq):
    return detect_shots(video_id, req)


# --------------------------------------------------------------------------- #
# 分析
# --------------------------------------------------------------------------- #
class AnalyzeReq(BaseModel):
    handedness: Handedness = "right"
    view: View = "side"
    quality: Quality = "accurate"
    contact_frames: Optional[list[int]] = Field(default=None, max_length=30)  # None = 自動切段
    contact_frame: Optional[int] = None  # 相容 v1


@app.post("/api/videos/{video_id}/analyze")
def analyze(video_id: str, req: AnalyzeReq):
    d = video_dir(video_id)
    two = _two_stage(d, req.quality)
    ranges = ({"model": (0, 0.05), "pose": (0.05, 0.45), "shots": (0.45, 0.55), "pose2": (0.55, 0.8),
               "score": (0.8, 0.82), "render": (0.82, 1.0)} if two else
              {"model": (0, 0.05), "pose": (0.05, 0.7), "shots": (0.7, 0.78), "score": (0.78, 0.8),
               "render": (0.8, 1.0)})
    job = jobs.new_job("analyze", video_id, ranges)
    contacts_req = req.contact_frames or ([req.contact_frame] if req.contact_frame is not None else None)

    def work(job, ctx: Ctx):
        coarse = coarse_pose(d, req.quality, ctx)
        k0, _ = clean_keypoints(coarse.keypoints, coarse.fps)
        if contacts_req:
            shot_list = [{"index": i, "contact_frame": int(c), "source": "manual"} for i, c in enumerate(sorted(contacts_req))]
        else:
            shot_list = shots.detect_shots(d / "video.mp4", k0, coarse.fps, req.handedness, ctx)
            if not shot_list:
                raise ValueError("偵測不到揮拍動作，請手動指定擊球幀")
        contacts = [s["contact_frame"] for s in shot_list]
        track = fine_pose(d, coarse, contacts, ctx) if two else coarse
        ctx.report("score", 0.0, "計算生物力學指標 …")
        kps, valid = clean_keypoints(track.keypoints, track.fps)
        results, errors = [], []
        for s in shot_list:
            try:
                r = biomech.analyze(kps, track.fps, req.handedness, req.view, s["contact_frame"], track.boxes, valid)
                r.update({"index": len(results), "source": s.get("source", "auto"),
                          "wrist_peak_frame": s.get("wrist_peak_frame")})
                results.append(r)
            except ValueError as e:
                errors.append(f"第 {s['index'] + 1} 拍：{e}")
        if not results:
            raise ValueError("；".join(errors) or "無法分析")
        summary = biomech.aggregate(results) if len(results) > 1 else {
            k: results[0][k] for k in ("total_score", "grade", "grade_label", "summary", "priority", "metrics")
        } | {"consistency": None, "score_std": 0.0, "shot_totals": [results[0]["total_score"]]}
        out = d / f"annotated_{job['id']}.mp4"
        render_annotated(d / "video.mp4", out, kps, results, biomech.side_indices(req.handedness), track.fps,
                         progress=lambda f: ctx.report("render", f, f"繪製標註影片 {f * 100:.0f}%"))
        filename = (d / "filename.txt").read_text(encoding="utf-8") if (d / "filename.txt").exists() else "video"
        result = {**summary, "shots": results, "errors": errors, "fps": track.fps, "frame_count": len(kps),
                  "handedness": req.handedness, "view": req.view, "quality": req.quality, "two_stage": two,
                  "models_used": track.model, "filename": filename,
                  "contact_frame": results[0]["contact_frame"], "window": results[0]["window"],
                  "contact_source": results[0]["source"],
                  "video_url": f"/api/history/{job['id']}/video", "history_id": job["id"]}
        history.save(job["id"], result, filename, out, kps, track.fps)
        return result

    return jobs.public(jobs.submit(job, work))


# --------------------------------------------------------------------------- #
# 任務
# --------------------------------------------------------------------------- #
def _job(job_id: str) -> dict:
    job = jobs.JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "找不到任務")
    return job


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str):
    return jobs.public(_job(job_id))


@app.get("/api/jobs/{job_id}/events")
async def job_events(job_id: str):
    _job(job_id)
    return StreamingResponse(jobs.event_stream(job_id), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/api/jobs/{job_id}/cancel")
def job_cancel(job_id: str):
    _job(job_id)
    return {"ok": jobs.cancel(job_id)}


@app.get("/api/jobs/{job_id}/video")
def job_video(job_id: str):
    job = _job(job_id)
    if job["status"] != "done":
        raise HTTPException(404, "結果影片尚未完成")
    if job["type"] == "compare":
        path = config.COMPARE_DIR / f"{job_id}.mp4"
    else:
        path = config.HISTORY_DIR / f"{job_id}.mp4"
    if not path.exists():
        raise HTTPException(404, "找不到結果影片")
    return FileResponse(path, media_type="video/mp4", content_disposition_type="inline")


# --------------------------------------------------------------------------- #
# 歷史紀錄
# --------------------------------------------------------------------------- #
@app.get("/api/history")
def history_list():
    return {"items": history.list_all()}


@app.get("/api/history/{hid}")
def history_get(hid: str):
    r = history.get(hid)
    if not r:
        raise HTTPException(404, "找不到紀錄")
    return r


class HistoryPatch(BaseModel):
    is_demo: Optional[bool] = None
    note: Optional[str] = None


@app.patch("/api/history/{hid}")
def history_patch(hid: str, req: HistoryPatch):
    r = history.update(hid, req.is_demo, req.note)
    if not r:
        raise HTTPException(404, "找不到紀錄")
    return r


@app.delete("/api/history/{hid}")
def history_delete(hid: str):
    if not history.delete(hid):
        raise HTTPException(404, "找不到紀錄")
    return {"ok": True}


@app.get("/api/history/{hid}/video")
def history_video(hid: str):
    p = config.HISTORY_DIR / f"{hid}.mp4"
    if not hid.isalnum() or not p.exists():
        raise HTTPException(404, "找不到影片")
    return FileResponse(p, media_type="video/mp4", content_disposition_type="inline")


# --------------------------------------------------------------------------- #
# 對照（你 vs 示範 / 任兩次分析）
# --------------------------------------------------------------------------- #
class CompareReq(BaseModel):
    a: str
    b: str
    shot_a: int = 0
    shot_b: int = 0


@app.post("/api/compare")
def compare_start(req: CompareReq):
    ra, rb = history.get(req.a), history.get(req.b)
    if not ra or not rb:
        raise HTTPException(404, "找不到要比較的紀錄")
    job = jobs.new_job("compare", None, {"render": (0, 1)})

    def pack(rec: dict, shot: int, label: str) -> tuple[dict, dict]:
        res = rec["result"]
        shots_ = res.get("shots") or [res]
        s = shots_[max(0, min(shot, len(shots_) - 1))]
        kps, fps = history.load_pose(rec["id"])
        return ({"kps": kps, "fps": fps, "video": config.HISTORY_DIR / f"{rec['id']}.mp4",
                 "contact": s["contact_frame"], "handedness": res["handedness"],
                 "fdir": s.get("forward_direction", 1), "label": label}, s)

    def work(job, ctx: Ctx):
        pa, sa = pack(ra, req.shot_a, "你")
        pb, sb = pack(rb, req.shot_b, "示範" if rb["is_demo"] else "對照")
        out = config.COMPARE_DIR / f"{job['id']}.mp4"
        compare.render_compare(pa, pb, out, ctx)
        return {"video_url": f"/api/jobs/{job['id']}/video", "diff": compare.metric_diff(sa, sb),
                "a": {"id": ra["id"], "filename": ra["filename"], "total": sa["total_score"], "shot": req.shot_a},
                "b": {"id": rb["id"], "filename": rb["filename"], "total": sb["total_score"], "shot": req.shot_b,
                      "is_demo": rb["is_demo"]}}

    return jobs.public(jobs.submit(job, work))


# --------------------------------------------------------------------------- #
# 暫存管理
# --------------------------------------------------------------------------- #
@app.get("/api/storage")
def storage():
    return cleanup.usage()


class CleanupReq(BaseModel):
    max_age_days: Optional[float] = None


@app.post("/api/storage/cleanup")
def storage_cleanup(req: CleanupReq):
    return cleanup.cleanup(req.max_age_days, keep=_active_videos()) | cleanup.usage()


# 若已 build 前端，直接由後端提供（單一埠 http://localhost:8000）
if config.FRONTEND_DIST.exists():
    app.mount("/", StaticFiles(directory=config.FRONTEND_DIST, html=True), name="frontend")


