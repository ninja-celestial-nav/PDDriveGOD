"""骨架追蹤（兩階段）、主要球員選擇與關鍵點前處理。

兩階段策略（品質 = 精準、影片長於 TWO_STAGE_MIN_S）：
  第 1 階段：快速模型（yolo11s-pose）掃過整段影片 → 找出每次擊球的時間點。
  第 2 階段：精準模型（yolo11m-pose）只跑每次擊球前後 SEGMENT_PAD_S 秒。
結果合併成一份與影片等長的關鍵點陣列（精準結果覆蓋快速結果）。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

import cv2
import numpy as np
from scipy.signal import savgol_filter

from . import config
from .models import MODELS, ProgressCb

# COCO 17 關鍵點索引
NOSE = 0
L_SHOULDER, R_SHOULDER = 5, 6
L_ELBOW, R_ELBOW = 7, 8
L_WRIST, R_WRIST = 9, 10
L_HIP, R_HIP = 11, 12
L_KNEE, R_KNEE = 13, 14
L_ANKLE, R_ANKLE = 15, 16

SKELETON = [
    (5, 7), (7, 9), (6, 8), (8, 10),
    (5, 6), (11, 12), (5, 11), (6, 12),
    (11, 13), (13, 15), (12, 14), (14, 16),
    (0, 5), (0, 6),
]


class Cancelled(Exception):
    """使用者取消任務。"""


@dataclass
class Ctx:
    """任務上下文：回報進度 + 檢查是否取消。"""
    cb: Optional[ProgressCb] = None
    is_cancelled: Callable[[], bool] = field(default=lambda: False)
    stage_override: Optional[str] = None

    def report(self, stage: str, frac: float, msg: str) -> None:
        if self.is_cancelled():
            raise Cancelled()
        if self.cb:
            self.cb(self.stage_override or stage, frac, msg)


# --------------------------------------------------------------------------- #
# 影片資訊
# --------------------------------------------------------------------------- #
def probe_video(path: Path) -> dict:
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise ValueError("無法開啟影片檔")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    cap.release()
    if fps <= 1 or fps > 1000:
        fps = 30.0
    return {"fps": float(fps), "frame_count": n, "width": w, "height": h,
            "duration": n / fps if fps else 0.0}


# --------------------------------------------------------------------------- #
# 資料結構
# --------------------------------------------------------------------------- #
@dataclass
class PoseTrack:
    keypoints: np.ndarray  # (N, 17, 3) x, y, conf（原始，未過濾）
    boxes: np.ndarray  # (N, 4) xyxy，缺漏為 NaN
    computed: np.ndarray  # (N,) bool：此幀是否已跑過模型
    fps: float
    width: int
    height: int
    model: str = ""

    @classmethod
    def empty(cls, n: int, fps: float, w: int, h: int, model: str) -> "PoseTrack":
        return cls(np.full((n, 17, 3), np.nan, np.float32), np.full((n, 4), np.nan, np.float32),
                   np.zeros(n, bool), fps, w, h, model)

    def save(self, path: Path) -> None:
        np.savez_compressed(path, keypoints=self.keypoints, boxes=self.boxes, computed=self.computed,
                            meta=np.array([self.fps, self.width, self.height]), model=np.array(self.model))

    @classmethod
    def load(cls, path: Path) -> "PoseTrack":
        d = np.load(path)
        fps, w, h = d["meta"]
        n = len(d["keypoints"])
        computed = d["computed"] if "computed" in d else np.ones(n, bool)
        model = str(d["model"]) if "model" in d else ""
        return cls(d["keypoints"], d["boxes"], computed, float(fps), int(w), int(h), model)

    def merged_with(self, fine: "PoseTrack") -> "PoseTrack":
        kp, bx = self.keypoints.copy(), self.boxes.copy()
        m = fine.computed & ~np.isnan(fine.boxes[:, 0])
        kp[m], bx[m] = fine.keypoints[m], fine.boxes[m]
        return PoseTrack(kp, bx, self.computed | fine.computed, self.fps, self.width, self.height,
                         f"{self.model}+{fine.model}")


# --------------------------------------------------------------------------- #
# 追蹤
# --------------------------------------------------------------------------- #
def _iou(a: np.ndarray, b: np.ndarray) -> float:
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua > 0 else 0.0


def _read_dets(res) -> list[tuple[int, np.ndarray, np.ndarray]]:
    dets: list[tuple[int, np.ndarray, np.ndarray]] = []
    if res.boxes is None or not len(res.boxes) or res.keypoints is None:
        return dets
    boxes = res.boxes.xyxy.cpu().numpy()
    ids = (res.boxes.id.cpu().numpy().astype(int) if res.boxes.id is not None
           else -np.arange(1, len(boxes) + 1))
    kxy = res.keypoints.xy.cpu().numpy()
    kc = res.keypoints.conf.cpu().numpy() if res.keypoints.conf is not None else np.ones(kxy.shape[:2])
    for b, tid, xy, c in zip(boxes, ids, kxy, kc):
        dets.append((int(tid), b, np.concatenate([xy, c[:, None]], axis=1)))
    return dets


def _select_main(frames_dets, ref_boxes: Optional[np.ndarray]):
    """每幀挑出主要球員。

    有 ref_boxes（第 1 階段結果）時：選與參考框 IoU 最高者。
    否則：累積「框面積 × 關鍵點信心度」最高的追蹤 ID；ID 中途切換時以 IoU 接續。
    """
    n = len(frames_dets)
    kps = np.full((n, 17, 3), np.nan, np.float32)
    boxes = np.full((n, 4), np.nan, np.float32)
    if ref_boxes is not None:
        last = None
        for i, dets in enumerate(frames_dets):
            ref = ref_boxes[i] if not np.isnan(ref_boxes[i, 0]) else last
            if not dets or ref is None:
                continue
            best = max(dets, key=lambda d: _iou(d[1], ref))
            if _iou(best[1], ref) > 0.2:
                boxes[i], kps[i] = best[1], best[2]
                last = best[1]
        return kps, boxes

    score: dict[int, float] = {}
    for dets in frames_dets:
        for tid, b, kp in dets:
            if tid >= 0:
                score[tid] = score.get(tid, 0.0) + (b[2] - b[0]) * (b[3] - b[1]) * float(np.mean(kp[:, 2]))
    main_id = max(score, key=score.get) if score else -1
    last_box: Optional[np.ndarray] = None
    for i, dets in enumerate(frames_dets):
        chosen = next(((b, kp) for tid, b, kp in dets if tid == main_id and main_id >= 0), None)
        if chosen is None and dets:
            if last_box is not None:
                best = max(dets, key=lambda d: _iou(d[1], last_box))
                if _iou(best[1], last_box) > 0.3:
                    chosen = (best[1], best[2])
            elif main_id < 0:
                best = max(dets, key=lambda d: (d[1][2] - d[1][0]) * (d[1][3] - d[1][1]))
                chosen = (best[1], best[2])
        if chosen is not None:
            boxes[i], kps[i] = chosen
            last_box = chosen[0]
    return kps, boxes


def track_range(path: Path, model_name: str, start: int, end: int, ctx: Ctx,
                ref_boxes: Optional[np.ndarray] = None, progress_base: tuple[int, int] = (0, 1),
                label: str = "") -> tuple[np.ndarray, np.ndarray]:
    """對 [start, end] 幀以 model.track(persist=True) 追蹤，回傳該區段的 (kps, boxes)。"""
    model = MODELS.get(model_name, ctx.cb)
    cap = cv2.VideoCapture(str(path))
    cap.set(cv2.CAP_PROP_POS_FRAMES, start)
    frames_dets = []
    done_before, total = progress_base
    for j, i in enumerate(range(start, end + 1)):
        ok, frame = cap.read()
        if not ok:
            break
        res = model.track(frame, persist=j > 0, verbose=False, conf=0.25, device=config.DEVICE,
                          tracker="bytetrack.yaml")[0]
        frames_dets.append(_read_dets(res))
        if j % 3 == 0:
            k = done_before + j + 1
            ctx.report("pose", min(1.0, k / max(1, total)), f"{label}骨架追蹤 第 {k} / {total} 幀")
    cap.release()
    ref = ref_boxes[start:start + len(frames_dets)] if ref_boxes is not None else None
    return _select_main(frames_dets, ref)


def _fake_track(path: Path, model: str) -> PoseTrack:
    from .synthetic import multi_shot

    info = probe_video(path)
    kps, boxes = multi_shot(info["frame_count"], info["fps"], info["width"], info["height"])
    return PoseTrack(kps.astype(np.float32), boxes.astype(np.float32), np.ones(len(kps), bool),
                     info["fps"], info["width"], info["height"], model)


def full_track(path: Path, model_name: str, ctx: Ctx, label: str = "") -> PoseTrack:
    info = probe_video(path)
    if config.FAKE_POSE:
        return _fake_track(path, model_name)
    n = info["frame_count"]
    kps, boxes = track_range(path, model_name, 0, n - 1, ctx, progress_base=(0, n), label=label)
    t = PoseTrack.empty(len(kps), info["fps"], info["width"], info["height"], model_name)
    t.keypoints[:], t.boxes[:], t.computed[:] = kps, boxes, True
    if np.isnan(boxes[:, 0]).all():
        raise ValueError("影片中未偵測到人物，請確認球員完整入鏡")
    return t


def refine_segments(path: Path, coarse: PoseTrack, segments: list[tuple[int, int]], model_name: str,
                    cache: Optional[PoseTrack], ctx: Ctx) -> PoseTrack:
    """以精準模型補跑指定區段（已算過的幀略過），回傳只含精準結果的 PoseTrack。"""
    n = len(coarse.keypoints)
    fine = cache if cache is not None and len(cache.keypoints) == n else PoseTrack.empty(
        n, coarse.fps, coarse.width, coarse.height, model_name)
    need = np.zeros(n, bool)
    for a, b in segments:
        need[max(0, a):min(n - 1, b) + 1] = True
    need &= ~fine.computed
    if config.FAKE_POSE:
        fine.keypoints[need], fine.boxes[need] = coarse.keypoints[need], coarse.boxes[need]
        fine.computed[need] = True
        return fine
    runs, i = [], 0
    while i < n:
        if need[i]:
            j = i
            while j + 1 < n and need[j + 1]:
                j += 1
            runs.append((i, j))
            i = j + 1
        else:
            i += 1
    total = int(need.sum())
    done = 0
    for a, b in runs:
        kps, boxes = track_range(path, model_name, a, b, ctx, ref_boxes=coarse.boxes,
                                 progress_base=(done, total), label="精準模型")
        m = len(kps)
        fine.keypoints[a:a + m], fine.boxes[a:a + m], fine.computed[a:a + m] = kps, boxes, True
        done += b - a + 1
    return fine


# --------------------------------------------------------------------------- #
# 關鍵點過濾 + 補值 + Savitzky–Golay 平滑
# --------------------------------------------------------------------------- #
def clean_keypoints(raw: np.ndarray, fps: float, conf_thr: float = config.KP_CONF_THRESHOLD
                    ) -> tuple[np.ndarray, np.ndarray]:
    """回傳 (smoothed (N,17,2) 含 NaN, valid_mask (N,17))。

    1. 信心度 < conf_thr 的點視為缺漏（valid_mask = False）。
    2. 缺漏以線性補值（缺口超過 0.3 秒不補）。
    3. savgol_filter 平滑（視窗約 0.2 秒、二次多項式）。
    """
    n = raw.shape[0]
    xy = raw[..., :2].astype(np.float64).copy()
    conf = raw[..., 2]
    valid = np.nan_to_num(conf, nan=0.0) >= conf_thr
    xy[~valid] = np.nan

    out = np.full_like(xy, np.nan)
    max_gap = max(2, int(round(fps * 0.3)))
    win = max(5, int(round(fps * 0.2)) | 1)
    idx = np.arange(n)
    for k in range(17):
        v = valid[:, k]
        if v.sum() < max(4, 0.1 * n):
            continue
        bad = np.zeros(n, dtype=bool)
        run_start = None
        for i in range(n):
            if not v[i]:
                if run_start is None:
                    run_start = i
            else:
                if run_start is not None and (i - run_start) > max_gap:
                    bad[run_start:i] = True
                run_start = None
        if run_start is not None and (n - run_start) > max_gap:
            bad[run_start:] = True
        first, last = idx[v][0], idx[v][-1]
        if first > max_gap:
            bad[:first] = True
        if n - 1 - last > max_gap:
            bad[last + 1:] = True
        for d in range(2):
            filled = np.interp(idx, idx[v], xy[v, k, d])
            w = min(win, n if n % 2 == 1 else n - 1)
            if w >= 5:
                filled = savgol_filter(filled, w, 2, mode="interp")
            filled[bad] = np.nan
            out[:, k, d] = filled
    return out, valid
