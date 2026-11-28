"""合成右手正手抽球骨架（不需 YOLO），供單元測試與 PBD_FAKE_POSE=1 的 E2E 測試使用。"""
from __future__ import annotations

import numpy as np


def _leg(hip, knee_angle_deg, thigh, shin, forward=1):
    half = np.radians((180 - knee_angle_deg) / 2)
    knee = hip + np.array([forward * np.sin(half) * thigh, np.cos(half) * thigh])
    ankle = knee + np.array([-forward * np.sin(half) * shin, np.cos(half) * shin])
    return knee, ankle


def forehand(n=61, contact=30, fps=30.0, good=True, L=200.0, cx=640.0):
    """單次正手：good=True 為標準動作，False 為站直、手打、擊球晚、揮拍平。"""
    t = np.arange(n)
    kps = np.zeros((n, 17, 3))
    kps[..., 2] = 0.95
    k30 = fps / 30.0

    def sig(c, w=2.0):
        return 1 / (1 + np.exp(-(t - c) / (w * k30)))

    hip_rot = sig(contact - 4 * k30) if good else sig(contact)
    sh_rot = sig(contact - 1 * k30) if good else sig(contact - 4 * k30)
    hip_y, sh_y = 500.0, 500.0 - L
    for i in range(n):
        k = kps[i]
        # 身體由側身（寬度大）轉向正面（寬度變小、穿越 0）
        hw = 0.7 * L * np.cos(np.radians(10 + 80 * hip_rot[i]))
        sw = 0.95 * L * np.cos(np.radians(5 + 95 * sh_rot[i]))
        k[11, :2] = [cx + hw / 2, hip_y]
        k[12, :2] = [cx - hw / 2, hip_y]
        k[5, :2] = [cx + sw / 2, sh_y]
        k[6, :2] = [cx - sw / 2, sh_y]
        k[0, :2] = [cx + 10, sh_y - 60]
        k[1, :2] = [cx + 15, sh_y - 70]
        k[2, :2] = [cx + 5, sh_y - 70]
        k[3, :2] = [cx + 25, sh_y - 65]
        k[4, :2] = [cx - 5, sh_y - 65]
        load = 135 if good else 170
        ka = load + (165 - load) * sig(contact + 2 * k30, 2.5)[i] if good else 170
        for hip_idx, knee_idx, ank_idx in ((11, 13, 15), (12, 14, 16)):
            kn, an = _leg(k[hip_idx, :2], ka, 120, 120)
            k[knee_idx, :2], k[ank_idx, :2] = kn, an
        s = (i - contact) / (5.0 * k30)
        if good:
            wx = cx + (0.6 + 0.9 * np.tanh(s)) * L
            wy = sh_y + 0.9 * L - 0.55 * L * (np.tanh(s) + 1) * 1.1
        else:
            wx = cx + (-0.3 + 0.8 * np.tanh(s)) * L
            wy = sh_y + 0.8 * L
        k[10, :2] = [wx, wy]
        k[8, :2] = [(k[6, 0] + wx) / 2, (k[6, 1] + wy) / 2 + (25 if good else 5)]
        k[9, :2] = [cx + 20, sh_y + 0.8 * L]
        k[7, :2] = [cx + 25, sh_y + 0.4 * L]
    return kps


def multi_shot(n_frames: int, fps: float, width: int = 1280, height: int = 720):
    """產生含多次正手的整段骨架（每 2 秒一拍），並回傳 (kps, boxes)。"""
    L = height * 0.22
    cx = width * 0.5
    kps = np.zeros((n_frames, 17, 3))
    period = int(round(2.0 * fps))
    half = period // 2
    for start in range(0, n_frames, period):
        seg = forehand(n=period, contact=half, fps=fps, good=(start // period) % 2 == 0, L=L, cx=cx)
        seg[..., 1] += height * 0.6 - 500.0  # 髖部置於畫面約 60% 高度
        m = min(period, n_frames - start)
        kps[start:start + m] = seg[:m]
    # 每拍之間以 0.5 秒慢慢回到準備姿勢（避免段落接縫產生假的速度峰值）
    r = int(round(0.5 * fps))
    for b in range(period, n_frames, period):
        a0 = kps[b - r - 1].copy()
        for j in range(r):
            alpha = (j + 1) / (r + 1)
            kps[b - r + j] = (1 - alpha) * a0 + alpha * kps[b]
    xy = kps[..., :2]
    boxes = np.stack([xy[..., 0].min(1) - 20, xy[..., 1].min(1) - 40, xy[..., 0].max(1) + 20,
                      xy[..., 1].max(1) + 20], axis=1)
    return kps, boxes
