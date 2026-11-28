"""兩次揮拍對照：左＝你、中＝正規化骨架疊圖、右＝示範，三者以擊球幀對齊。"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

import cv2
import numpy as np

from .biomech import METRIC_KEYS, side_indices, torso_length
from .pose import L_HIP, R_HIP, SKELETON, Ctx
from .video import ACCENT, HILITE, ORANGE, WHITE, H264Writer, TextLayer, draw_skeleton

PANEL_W, PANEL_H = 480, 720
OUT_FPS = 30.0
SPAN_S = 0.8


def _read_frames(video: Path, frames: list[int]) -> dict[int, np.ndarray]:
    want = sorted(set(f for f in frames if f >= 0))
    out: dict[int, np.ndarray] = {}
    if not want:
        return out
    cap = cv2.VideoCapture(str(video))
    cap.set(cv2.CAP_PROP_POS_FRAMES, want[0])
    i = want[0]
    wset = set(want)
    while i <= want[-1]:
        ok, f = cap.read()
        if not ok:
            break
        if i in wset:
            out[i] = f
        i += 1
    cap.release()
    return out


def _crop_box(kps: np.ndarray, frames: list[int], w: int, h: int) -> tuple[int, int, int, int]:
    pts = kps[[f for f in frames if 0 <= f < len(kps)]].reshape(-1, 2)
    pts = pts[~np.isnan(pts).any(axis=1)]
    if len(pts) == 0:
        return 0, 0, w, h
    x0, y0 = pts.min(0)
    x1, y1 = pts.max(0)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    bh = (y1 - y0) * 1.35
    bw = max((x1 - x0) * 1.25, bh * PANEL_W / PANEL_H)
    bh = max(bh, bw * PANEL_H / PANEL_W)
    x0, y0 = int(cx - bw / 2), int(cy - bh / 2)
    return x0, y0, int(bw), int(bh)


def _crop(frame: np.ndarray, box) -> np.ndarray:
    x, y, bw, bh = box
    h, w = frame.shape[:2]
    canvas = np.zeros((bh, bw, 3), np.uint8)
    sx0, sy0, sx1, sy1 = max(0, x), max(0, y), min(w, x + bw), min(h, y + bh)
    if sx1 > sx0 and sy1 > sy0:
        canvas[sy0 - y:sy1 - y, sx0 - x:sx1 - x] = frame[sy0:sy1, sx0:sx1]
    return cv2.resize(canvas, (PANEL_W, PANEL_H))


def _normalize(k: np.ndarray, L: float, fdir: int) -> np.ndarray:
    """以髖中點為原點、軀幹長縮放到 150px，並把揮拍方向統一為向右。"""
    hip = (k[L_HIP] + k[R_HIP]) / 2
    if np.isnan(hip).any():
        return np.full_like(k, np.nan)
    p = (k - hip) * (150.0 / L)
    if fdir < 0:
        p[:, 0] *= -1
    return p + np.array([PANEL_W / 2, PANEL_H * 0.58])


def _swap_lr(k: np.ndarray) -> np.ndarray:
    """左右手互換：慣用手不同時交換左右關鍵點，讓兩人的持拍手以同一顏色比對。"""
    idx = [0, 2, 1, 4, 3, 6, 5, 8, 7, 10, 9, 12, 11, 14, 13, 16, 15]
    return k[idx]


def render_compare(a: dict, b: dict, dst: Path, ctx: Optional[Ctx] = None) -> dict:
    """a / b：{kps, fps, video, contact, handedness, fdir, label}"""
    n_out = int(round(2 * SPAN_S * OUT_FPS)) + 1
    times = np.linspace(-SPAN_S, SPAN_S, n_out)
    for s in (a, b):
        s["frames"] = [int(round(s["contact"] + t * s["fps"])) for t in times]
        s["L"] = torso_length(s["kps"], slice(max(0, s["frames"][0]), max(1, s["frames"][-1])))
        s["raw"] = _read_frames(s["video"], s["frames"])
        h, w = next(iter(s["raw"].values())).shape[:2] if s["raw"] else (PANEL_H, PANEL_W)
        s["box"] = _crop_box(s["kps"], s["frames"], w, h)
    same_hand = a["handedness"] == b["handedness"]
    side_a = side_indices(a["handedness"])
    writer = H264Writer(dst, PANEL_W * 3, PANEL_H, OUT_FPS)
    try:
        for j, t in enumerate(times):
            if ctx:
                ctx.report("render", j / n_out, f"繪製對照影片 {j + 1} / {n_out}")
            panels = []
            for s, color in ((a, ACCENT), (b, ORANGE)):
                f = s["frames"][j]
                frame = s["raw"].get(f)
                if frame is None:
                    frame = np.zeros((PANEL_H, PANEL_W, 3), np.uint8)
                    panels.append(frame)
                else:
                    panels.append(_crop(frame, s["box"]))
            # 中間：正規化骨架疊圖
            mid = np.full((PANEL_H, PANEL_W, 3), (24, 18, 14), np.uint8)
            for gx in range(0, PANEL_W, 40):
                cv2.line(mid, (gx, 0), (gx, PANEL_H), (40, 34, 30), 1)
            for gy in range(0, PANEL_H, 40):
                cv2.line(mid, (0, gy), (PANEL_W, gy), (40, 34, 30), 1)
            kb = b["kps"][b["frames"][j]] if 0 <= b["frames"][j] < len(b["kps"]) else None
            ka = a["kps"][a["frames"][j]] if 0 <= a["frames"][j] < len(a["kps"]) else None
            if kb is not None and not np.isnan(b["L"]):
                nb = _normalize(kb, b["L"], b["fdir"])
                if not same_hand:
                    nb = _swap_lr(nb)
                mid = draw_skeleton(mid, nb, side_a, 3, color=ORANGE, arm_color=ORANGE, joint_color=ORANGE, alpha=0.9)
            if ka is not None and not np.isnan(a["L"]):
                na = _normalize(ka, a["L"], a["fdir"])
                mid = draw_skeleton(mid, na, side_a, 3, color=ACCENT, arm_color=ACCENT, joint_color=WHITE, alpha=0.95)
            frame = np.hstack([panels[0], mid, panels[1]])
            if abs(t) < 0.5 / OUT_FPS:
                cv2.rectangle(frame, (0, 0), (PANEL_W * 3 - 1, PANEL_H - 1), HILITE, 8)
            text = TextLayer(1.0)
            text.add(a["label"], "YOU", (16, 14), 24, ACCENT)
            text.add(b["label"], "DEMO", (PANEL_W * 2 + 16, 14), 24, ORANGE)
            text.add("骨架疊圖（已對齊擊球幀）", "Overlay (aligned at contact)", (PANEL_W + 16, 14), 20, WHITE)
            text.add(f"t = {t * 1000:+.0f} ms", f"t = {t * 1000:+.0f} ms", (PANEL_W + 16, PANEL_H - 50), 22,
                     HILITE if abs(t) < 0.5 / OUT_FPS else WHITE)
            writer.write(text.render(frame))
        writer.close()
    except BaseException:
        writer.abort()
        raise
    return {"frames": n_out, "fps": OUT_FPS}


def metric_diff(ra: dict, rb: dict) -> list[dict]:
    out = []
    ma = {m["key"]: m for m in ra["metrics"]}
    mb = {m["key"]: m for m in rb["metrics"]}
    for k in METRIC_KEYS:
        a, b = ma.get(k), mb.get(k)
        if not a or not b:
            continue
        out.append({"key": k, "name": a["name"], "a": a["score"], "b": b["score"],
                    "diff": None if a["score"] is None or b["score"] is None else a["score"] - b["score"],
                    "a_measured": a["measured"], "b_measured": b["measured"]})
    return out
