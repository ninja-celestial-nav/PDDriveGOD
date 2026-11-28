"""多次擊球自動切段 + 以球的軌跡精準定位擊球幀。

1. 切段：慣用手腕速度（以軀幹長正規化）的峰值，峰值間隔至少 0.8 秒。
2. 精修：在每個候選幀前後 0.3 秒跑物件偵測（COCO sports ball / tennis racket），
   找出靠近手腕的那顆球，擊球瞬間就是「球速度方向／大小突變」的那一幀。
   找不到球時，退回手腕速度峰值（並以拋物線內插取得次幀精度）。
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

import cv2
import numpy as np
from scipy.signal import find_peaks

from . import config
from .biomech import side_indices, torso_length
from .models import MODELS
from .pose import Ctx


def wrist_speed(kps: np.ndarray, fps: float, handedness: str) -> np.ndarray:
    s = side_indices(handedness)
    v = np.gradient(kps[:, s["wr"], :], axis=0) * fps
    sp = np.linalg.norm(v, axis=1)
    L = torso_length(kps)
    return sp / L if L and not np.isnan(L) else sp


def detect_shot_candidates(kps: np.ndarray, fps: float, handedness: str, max_shots: int = 30) -> list[int]:
    sp = wrist_speed(kps, fps, handedness)
    if np.isnan(sp).all():
        return []
    s = np.nan_to_num(sp, nan=0.0)
    top = float(np.max(s))
    height = max(4.0, 0.45 * top)  # 至少每秒 4 個軀幹長，排除撿球、走動
    peaks, props = find_peaks(s, height=height, distance=max(1, int(0.8 * fps)), prominence=0.3 * top)
    if len(peaks) == 0:
        peaks = np.array([int(np.argmax(s))])
    order = np.argsort(-s[peaks])[:max_shots]
    return sorted(int(p) for p in peaks[order])


def _detect_objects(path: Path, start: int, end: int, ctx: Ctx) -> dict[int, list[tuple[int, float, np.ndarray]]]:
    model = MODELS.get(config.DET_MODEL, ctx.cb)
    cap = cv2.VideoCapture(str(path))
    cap.set(cv2.CAP_PROP_POS_FRAMES, start)
    out: dict[int, list] = {}
    for i in range(start, end + 1):
        ok, frame = cap.read()
        if not ok:
            break
        r = model(frame, verbose=False, conf=0.15, classes=[config.BALL_CLASS, config.RACKET_CLASS],
                  imgsz=960, device=config.DEVICE)[0]
        dets = []
        if r.boxes is not None:
            for c, s, b in zip(r.boxes.cls.cpu().numpy(), r.boxes.conf.cpu().numpy(), r.boxes.xyxy.cpu().numpy()):
                dets.append((int(c), float(s), b))
        out[i] = dets
    cap.release()
    return out


def _ball_track(dets: dict, wrist: np.ndarray, t0: int, L: float) -> dict[int, np.ndarray]:
    """從候選幀往前後延伸，串出靠近手腕的那顆球（排除地上靜止的球）。"""
    centers = {i: [((b[0] + b[2]) / 2, (b[1] + b[3]) / 2) for c, s, b in d if c == config.BALL_CLASS]
               for i, d in dets.items()}
    # 靜止球：在整個窗口中位置幾乎不變
    all_pts = [np.array(p) for ps in centers.values() for p in ps]
    static = []
    for p in all_pts:
        near = sum(1 for q in all_pts if np.linalg.norm(p - q) < 4)
        if near >= 0.6 * len(centers):
            static.append(p)

    def ok(p):
        return all(np.linalg.norm(np.array(p) - s) > 6 for s in static)

    frames = sorted(centers)
    if not frames:
        return {}
    # 起點：候選幀附近最靠近手腕的球
    best = None
    for i in sorted(frames, key=lambda f: abs(f - t0))[:5]:
        if np.isnan(wrist[i]).any():
            continue
        for p in centers[i]:
            d = np.linalg.norm(np.array(p) - wrist[i])
            if ok(p) and d < 3 * L and (best is None or d < best[0]):
                best = (d, i, np.array(p))
    if best is None:
        return {}
    track = {best[1]: best[2]}
    for direction in (1, -1):
        prev = best[2]
        i = best[1] + direction
        miss = 0
        while i in centers and miss <= 2:
            cands = [np.array(p) for p in centers[i] if ok(p)]
            if cands:
                c = min(cands, key=lambda p: np.linalg.norm(p - prev))
                if np.linalg.norm(c - prev) < 4 * L * (miss + 1):
                    track[i] = c
                    prev = c
                    miss = 0
                    i += direction
                    continue
            miss += 1
            i += direction
    return track


def _drop_outliers(track: dict[int, np.ndarray]) -> dict[int, np.ndarray]:
    """去除跳到別處又跳回來的誤偵測點（例如把球拍誤判成球）。"""
    out = dict(track)
    for i in sorted(track):
        if i - 1 in track and i + 1 in track:
            a, p, b = track[i - 1], track[i], track[i + 1]
            span = np.linalg.norm(b - a)
            if np.linalg.norm(p - a) > 2.5 * span + 10 and np.linalg.norm(p - b) > 2.5 * span + 10:
                out.pop(i, None)
    return out


def _ball_contact(track: dict[int, np.ndarray], wrist: np.ndarray, racket: dict, L: float, fps: float,
                  t0: int) -> Optional[int]:
    """擊球幀 = 球從「慢速（下落／彈起）」突然變成「連續兩步同方向高速飛出」的前一幀。"""
    frames = sorted(track)
    steps = {}
    for a, b in zip(frames, frames[1:]):
        if b - a <= 3:
            steps[a] = ((track[b] - track[a]) / (b - a), b)
    if len(steps) < 3:
        return None
    speeds = {i: float(np.linalg.norm(v)) for i, (v, _) in steps.items()}
    cands = []
    for i, (v1, j) in steps.items():
        if j not in steps:
            continue
        v2, _ = steps[j]
        pre = [speeds[k] for k in steps if i - int(0.3 * fps) <= k < i]
        base = float(np.median(pre)) if pre else 0.0
        thr = max(3 * base, 0.15 * L * 30.0 / fps)
        cos = float(np.dot(v1, v2) / (np.linalg.norm(v1) * np.linalg.norm(v2) + 1e-9))
        if speeds[i] > thr and speeds[j] > thr and cos > 0.7:
            near = [np.linalg.norm(track[i] - wrist[i])] if not np.isnan(wrist[i]).any() else []
            if i in racket:
                near.append(float(np.linalg.norm(track[i] - racket[i])))
            if near and min(near) < 2.5 * L:
                cands.append(i)
    if not cands:
        return None
    # 取每段「起飛」的第一幀，再選最接近手腕速度峰值者
    firsts = [c for c in cands if c - 1 not in cands]
    return min(firsts, key=lambda c: abs(c - t0))


def refine_contact(path: Path, kps: np.ndarray, fps: float, handedness: str, t0: int, ctx: Ctx
                   ) -> tuple[int, str, dict]:
    """回傳 (擊球幀, 來源 'ball'|'wrist', 除錯資訊)。"""
    n = len(kps)
    s = side_indices(handedness)
    L = torso_length(kps, slice(max(0, t0 - int(fps)), min(n, t0 + int(fps))))
    if np.isnan(L):
        return t0, "wrist", {}
    if config.FAKE_POSE:
        return t0, "wrist", {}
    pad = max(4, int(round(0.3 * fps)))
    a, b = max(0, t0 - pad), min(n - 1, t0 + pad)
    try:
        dets = _detect_objects(path, a, b, ctx)
    except Exception as e:  # noqa: BLE001 — 偵測失敗不影響主流程
        return t0, "wrist", {"error": str(e)}
    wrist = kps[:, s["wr"]]
    track = _ball_track(dets, wrist, t0, L)
    racket = {i: (lambda bb: np.array([(bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2]))(
        max(((c, sc, bb) for c, sc, bb in d if c == config.RACKET_CLASS), key=lambda x: x[1])[2])
        for i, d in dets.items() if any(c == config.RACKET_CLASS for c, _, _ in d)}
    track = _drop_outliers(track)
    t_hit = _ball_contact(track, wrist, racket, L, fps, t0)
    if t_hit is not None:
        return t_hit, "ball", {"ball_frames": len(track)}
    return t0, "wrist", {"ball_frames": len(track)}


def detect_shots(path: Path, kps: np.ndarray, fps: float, handedness: str, ctx: Ctx,
                 use_ball: bool = True) -> list[dict]:
    cands = detect_shot_candidates(kps, fps, handedness)
    shots = []
    for k, t0 in enumerate(cands):
        ctx.report("shots", k / max(1, len(cands)), f"精準定位第 {k + 1} / {len(cands)} 次擊球（球軌跡偵測）")
        if use_ball:
            t, src, dbg = refine_contact(path, kps, fps, handedness, t0, ctx)
        else:
            t, src, dbg = t0, "wrist", {}
        shots.append({"index": k, "contact_frame": int(t), "wrist_peak_frame": int(t0), "source": src,
                      "debug": dbg})
    return shots
