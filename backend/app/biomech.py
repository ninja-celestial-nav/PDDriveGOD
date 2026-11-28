"""正手抽球生物力學評分引擎：五大指標、信心度、時間序列、繁體中文教練建議。

座標系：影像座標（x 向右、y 向下），單位像素。長度類量測以「軀幹長」
（肩中點到髖中點距離）正規化。評分門檻來自 thresholds.json（可校準）。
"""
from __future__ import annotations

import math
from typing import Optional

import numpy as np

from . import thresholds
from .pose import (L_ANKLE, L_ELBOW, L_HIP, L_KNEE, L_SHOULDER, L_WRIST, R_ANKLE, R_ELBOW, R_HIP,
                   R_KNEE, R_SHOULDER, R_WRIST)

METRIC_KEYS = ["lower_body", "kinetic_chain", "contact_point", "low_to_high", "elbow_follow"]


def side_indices(handedness: str) -> dict:
    """慣用手側的關鍵點索引。右手：右肩/右肘/右腕、後腳為右腳；對側肩為左肩。"""
    if handedness == "left":
        return dict(sh=L_SHOULDER, el=L_ELBOW, wr=L_WRIST, hip=L_HIP, knee=L_KNEE, ankle=L_ANKLE,
                    o_sh=R_SHOULDER, o_el=R_ELBOW, o_wr=R_WRIST, o_knee=R_KNEE, o_hip=R_HIP, o_ankle=R_ANKLE)
    return dict(sh=R_SHOULDER, el=R_ELBOW, wr=R_WRIST, hip=R_HIP, knee=R_KNEE, ankle=R_ANKLE,
                o_sh=L_SHOULDER, o_el=L_ELBOW, o_wr=L_WRIST, o_knee=L_KNEE, o_hip=L_HIP, o_ankle=L_ANKLE)


def joint_angle(a: np.ndarray, b: np.ndarray, c: np.ndarray) -> np.ndarray:
    """∠abc（度），輸入形狀 (..., 2)。"""
    ba = a - b
    bc = c - b
    cos = np.sum(ba * bc, axis=-1) / (np.linalg.norm(ba, axis=-1) * np.linalg.norm(bc, axis=-1) + 1e-9)
    return np.degrees(np.arccos(np.clip(cos, -1.0, 1.0)))


def _nan(x) -> bool:
    try:
        return x is None or bool(np.isnan(x))
    except TypeError:
        return False


def _clamp(v: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return float(max(lo, min(hi, v)))


def _lerp(x: float, x0: float, x1: float, y0: float, y1: float) -> float:
    if x1 == x0:
        return y1
    t = (x - x0) / (x1 - x0)
    return y0 + (y1 - y0) * max(0.0, min(1.0, t))


def window_half(fps: float) -> int:
    """擊球幀前後各取 0.5 秒（至少 5 幀）。30fps → 15 幀、120fps → 60 幀。"""
    return max(5, int(round(0.5 * fps)))


def five_frame(fps: float) -> int:
    """「擊球前後 5 幀」以 30fps 為基準換算到實際 FPS。"""
    return max(2, int(round(5 * fps / 30.0)))


def torso_length(kps: np.ndarray, frames: Optional[slice] = None) -> float:
    k = kps if frames is None else kps[frames]
    sh_mid = (k[:, L_SHOULDER] + k[:, R_SHOULDER]) / 2
    hip_mid = (k[:, L_HIP] + k[:, R_HIP]) / 2
    d = np.linalg.norm(sh_mid - hip_mid, axis=1)
    if np.isnan(d).all():
        return float("nan")
    return float(np.nanmedian(d))


def forward_direction(kps: np.ndarray, t: int, k: int, wr: int) -> int:
    """揮拍前進方向（影像 x 軸 +1 / -1）：由擊球前後手腕水平位移判斷。"""
    n = len(kps)
    a, b = max(0, t - k), min(n - 1, t + k)
    dx = kps[b, wr, 0] - kps[a, wr, 0]
    if np.isnan(dx) or abs(dx) < 1e-3:
        return 1
    return 1 if dx > 0 else -1


def peak_time(series: np.ndarray) -> float:
    """最大值所在位置，以拋物線內插取得次幀精度（解決低幀率時間差解析度不足）。"""
    if np.isnan(series).all():
        return float("nan")
    i = int(np.nanargmax(series))
    if 0 < i < len(series) - 1 and not np.isnan(series[i - 1]) and not np.isnan(series[i + 1]):
        y0, y1, y2 = series[i - 1], series[i], series[i + 1]
        den = y0 - 2 * y1 + y2
        if abs(den) > 1e-9:
            return i + 0.5 * (y0 - y2) / den
    return float(i)


def rotation_angle(kps: np.ndarray, a: int, b: int, ref_width: float) -> np.ndarray:
    """由左右兩點的水平投影寬度估計軀幹段繞垂直軸的轉角（度）。

    投影寬度 w = W·cos(φ)；W 為正對鏡頭時的寬度（取整段影片 95 百分位與人體比例的較大者）。
    φ = arccos(w/W)，由 0°（與畫面平行）連續變化到 180°，可跨越「側身 → 正對 → 打開」。
    """
    w = kps[:, a, 0] - kps[:, b, 0]
    r = np.clip(w / ref_width, -0.995, 0.995)
    return np.degrees(np.arccos(r))


def confidence_of(valid: Optional[np.ndarray], frames: slice, joints: list[int]) -> dict:
    """指標信心度：使用到的關鍵點中，原始偵測信心度 ≥ 0.5（非補值）的比例。"""
    if valid is None:
        return {"level": "high", "ratio": 1.0}
    v = valid[frames][:, joints]
    ratio = float(v.mean()) if v.size else 0.0
    level = "high" if ratio >= 0.85 else "medium" if ratio >= 0.6 else "low"
    return {"level": level, "ratio": round(ratio, 2)}


def _metric(key: str, name: str, score: Optional[float], measured: str, ideal: str,
            feedback: list[str], values: dict, conf: dict) -> dict:
    w = thresholds.load()["weights"][key]
    return {
        "key": key,
        "name": name,
        "score": None if score is None else round(_clamp(score)),
        "weight": w,
        "measured": measured,
        "ideal": ideal,
        "feedback": feedback,
        "confidence": conf,
        "values": {k: (v if isinstance(v, (str, list)) or v is None else None if _nan(v) else round(float(v), 2))
                   for k, v in values.items()},
    }


def _unavailable(key: str, name: str, ideal: str, why: str = "關鍵點偵測不足") -> dict:
    return _metric(key, name, None, "無法量測", ideal,
                   [f"{why}，無法評估此項。請確認球員全身入鏡、光線充足，並避免遮擋。"], {},
                   {"level": "low", "ratio": 0.0})


def _fmt(r) -> str:
    return f"{r[0]:g}–{r[1]:g}"


# --------------------------------------------------------------------------- #
# 指標 1：下肢蓄力
# --------------------------------------------------------------------------- #
def metric_lower_body(kps, valid, t, lo, hi, s, fps) -> dict:
    th = thresholds.load()["lower_body"]
    li, straight, ei = th["load_ideal"], th["load_too_straight"], th["extension_ideal"]
    key, name = "lower_body", "下肢蓄力"
    ideal = f"引拍最小膝角 {_fmt(li)}°；擊球後蹬伸 {_fmt(ei)}°"
    knee_d = joint_angle(kps[:, s["hip"]], kps[:, s["knee"]], kps[:, s["ankle"]])
    knee_o = joint_angle(kps[:, s["o_hip"]], kps[:, s["o_knee"]], kps[:, s["o_ankle"]])
    pre = slice(lo, t + 1)
    both = np.vstack([knee_d[pre], knee_o[pre]])
    if np.isnan(both).all():
        return _unavailable(key, name, ideal, "膝蓋或腳踝")
    # 蓄力腿 = 引拍期彎得最深的那條腿
    mins = [np.nanmin(x) if not np.isnan(x).all() else np.inf for x in both]
    leg = int(np.argmin(mins))
    load_series = both[leg]
    min_idx = int(np.nanargmin(load_series))
    min_knee = float(load_series[min_idx])
    knee_leg = knee_d if leg == 0 else knee_o
    # 擊球後 0.25 秒內該腿的最大伸展
    post = slice(t, min(len(kps) - 1, t + max(2, int(round(0.25 * fps)))) + 1)
    after = knee_leg[post]
    extension = float(np.nanmax(after) - min_knee) if not np.isnan(after).all() else float("nan")

    if min_knee < li[0]:
        s_load = _lerp(min_knee, li[0] - 30, li[0], 55, 100)
    elif min_knee <= li[1]:
        s_load = 100
    elif min_knee <= straight:
        s_load = _lerp(min_knee, li[1], straight, 100, 65)
    else:
        s_load = _lerp(min_knee, straight, 178, 60, 15)
    if np.isnan(extension):
        s_ext = 70.0
    elif extension < ei[0]:
        s_ext = _lerp(extension, 0, ei[0], 70, 100)  # 匹克球抽球常保持低重心，伸展少只輕微扣分
    elif extension <= ei[1]:
        s_ext = 100
    else:
        s_ext = _lerp(extension, ei[1], ei[1] + 25, 100, 70)
    score = 0.75 * s_load + 0.25 * s_ext

    fb: list[str] = []
    if min_knee > straight:
        fb.append(f"引拍時膝蓋幾乎打直（{min_knee:.0f}°），站得太直了！準備時屈膝下蹲到約 130°，重心放在後腳，像要坐上高腳椅。")
    elif min_knee > li[1]:
        fb.append(f"屈膝略淺（{min_knee:.0f}°），再多蹲一點點，讓腿部累積更多地面反作用力。")
    elif min_knee < li[0]:
        fb.append(f"下蹲過深（{min_knee:.0f}°），容易犧牲回位速度，抽球時保持約 130° 的運動姿勢即可。")
    else:
        fb.append(f"引拍下蹲深度理想（{min_knee:.0f}°），重心穩定。")
    if not np.isnan(extension):
        if extension < ei[0]:
            fb.append(f"擊球後腿部幾乎沒有蹬伸（{extension:.0f}°）。保持低重心很好，但可以在揮拍同時讓後腳蹬地，把力量往上傳。")
        elif extension > ei[1]:
            fb.append(f"擊球後腿部伸展很大（{extension:.0f}°），注意不要跳起或身體抬升過多而影響穩定。")
        else:
            fb.append(f"擊球時有適度蹬伸（{extension:.0f}°），下肢有參與發力。")
    measured = (f"最小膝角 {min_knee:.0f}°／蹬伸 {extension:.0f}°" if not np.isnan(extension)
                else f"最小膝角 {min_knee:.0f}°")
    conf = confidence_of(valid, slice(lo, post.stop), [L_HIP, R_HIP, L_KNEE, R_KNEE, L_ANKLE, R_ANKLE])
    return _metric(key, name, score, measured, ideal, fb,
                   {"min_knee_angle": min_knee, "knee_extension": extension,
                    "min_knee_frame": lo + min_idx, "load_leg": "dominant" if leg == 0 else "other"}, conf)


# --------------------------------------------------------------------------- #
# 指標 2：髖肩分離（動力鏈）
# --------------------------------------------------------------------------- #
def rotation_series(kps: np.ndarray, L: float) -> tuple[np.ndarray, np.ndarray]:
    def ref(a, b, ratio):
        w = np.abs(kps[:, a, 0] - kps[:, b, 0])
        p = np.nanpercentile(w, 95) if not np.isnan(w).all() else 0
        return max(float(p), ratio * L, 1.0)

    hip = rotation_angle(kps, L_HIP, R_HIP, ref(L_HIP, R_HIP, 0.55))
    sh = rotation_angle(kps, L_SHOULDER, R_SHOULDER, ref(L_SHOULDER, R_SHOULDER, 0.8))
    return hip, sh


def metric_kinetic_chain(kps, valid, t, lo, hi, fps, L) -> dict:
    th = thresholds.load()["kinetic_chain"]
    lag_i, min_rot, sep_i = th["lag_ideal_ms"], th["min_hip_rotation_deg"], th["separation_ideal_deg"]
    key, name = "kinetic_chain", "髖肩分離（動力鏈）"
    ideal = f"髖部轉速峰值領先肩膀 {_fmt(lag_i)} ms；髖肩分離 {_fmt(sep_i)}°"
    end = min(len(kps) - 1, t + max(2, int(round(0.1 * fps))))
    rng = slice(lo, end + 1)
    hip_all, sh_all = rotation_series(kps, L)
    hp, sp = hip_all[rng], sh_all[rng]
    if np.isnan(hp).sum() > len(hp) * 0.5 or np.isnan(sp).sum() > len(sp) * 0.5:
        return _unavailable(key, name, ideal, "髖部或肩膀")
    hv = np.abs(np.gradient(hp)) * fps
    sv = np.abs(np.gradient(sp)) * fps
    t_hip, t_sh = peak_time(hv), peak_time(sv)
    lag_ms = (t_sh - t_hip) / fps * 1000.0
    hip_range = float(np.nanmax(hp) - np.nanmin(hp))
    sh_range = float(np.nanmax(sp) - np.nanmin(sp))
    pre = slice(lo, t + 1)
    sep = np.abs(sh_all[pre] - hip_all[pre])
    separation = float(np.nanmax(sep)) if not np.isnan(sep).all() else float("nan")

    if lag_ms < 0:
        s_lag = max(10.0, 55 + lag_ms * 0.3)
    elif lag_ms < lag_i[0]:
        s_lag = _lerp(lag_ms, 0, lag_i[0], 70, 100)
    elif lag_ms <= lag_i[1]:
        s_lag = 100
    else:
        s_lag = max(50.0, 100 - (lag_ms - lag_i[1]) * 0.4)
    if np.isnan(separation):
        s_sep = 70.0
    elif separation < sep_i[0]:
        s_sep = _lerp(separation, 0, sep_i[0], 50, 100)
    elif separation <= sep_i[1]:
        s_sep = 100
    else:
        s_sep = _lerp(separation, sep_i[1], sep_i[1] + 40, 100, 70)
    score = 0.7 * s_lag + 0.3 * s_sep

    fb: list[str] = []
    if lag_ms < 0:
        fb.append(f"肩膀比髖部先轉（肩領先 {abs(lag_ms):.0f} ms），屬於「用手打球」。揮拍時先讓髖部朝球網方向轉開，肩膀和手臂隨後跟上，像甩鞭子一樣。")
    elif lag_ms < lag_i[0]:
        fb.append("髖部與肩膀幾乎同時轉動，身體像一塊木板。引拍時保持肩膀轉向側邊，由髖部先啟動，製造「扭轉」張力。")
    elif lag_ms <= lag_i[1]:
        fb.append(f"髖部領先肩膀 {lag_ms:.0f} ms 啟動，由核心帶動的動力鏈順序正確！")
    else:
        fb.append(f"髖部與肩膀間隔過久（{lag_ms:.0f} ms），能量在中段流失，讓轉體更連貫、一氣呵成。")
    if not np.isnan(separation) and separation < sep_i[0]:
        fb.append(f"引拍時髖肩分離角度小（{separation:.0f}°），試著肩膀多轉一點、髖部稍微留住，像擰毛巾一樣蓄力。")
    if hip_range < min_rot:
        score -= 15
        fb.append(f"髖部轉動幅度偏小（{hip_range:.0f}°），引拍時讓後側髖部向後收，擊球時再用力朝前轉出。")
    measured = f"髖→肩 {lag_ms:+.0f} ms／分離 {separation:.0f}°" if not np.isnan(separation) else f"髖→肩 {lag_ms:+.0f} ms"
    conf = confidence_of(valid, rng, [L_HIP, R_HIP, L_SHOULDER, R_SHOULDER])
    return _metric(key, name, score, measured, ideal, fb,
                   {"lag_ms": lag_ms, "separation_deg": separation, "hip_rotation_range_deg": hip_range,
                    "shoulder_rotation_range_deg": sh_range, "hip_peak_frame": lo + t_hip,
                    "shoulder_peak_frame": lo + t_sh}, conf)


# --------------------------------------------------------------------------- #
# 指標 3：擊球點位置
# --------------------------------------------------------------------------- #
def estimate_paddle(k: np.ndarray, s: dict, L: float, valid_t: Optional[np.ndarray], th: dict):
    """推估擊球瞬間的拍面中心（影像座標）。

    假設：正手抽球擊球時手腕接近中立，球拍大致沿前臂方向延伸；匹克球拍面中心距握點約 25–30 cm，
    與成人前臂長相近，所以拍面中心 ≈ 手腕 + (手腕 − 手肘) × paddle_reach_forearm（預設 1.0）。
    用前臂投影長度（而非固定長度）可自動隨前臂朝向鏡頭的透視縮短。
    回傳 (point 或 None, 退回原因)。
    """
    el, wr = k[s["el"]], k[s["wr"]]
    if np.isnan(el).any() or np.isnan(wr).any():
        return None, "手肘或手腕未偵測到"
    if valid_t is not None and not (valid_t[s["el"]] and valid_t[s["wr"]]):
        return None, "擊球瞬間手肘或手腕為推算值"
    fa = wr - el
    if np.linalg.norm(fa) < th.get("min_forearm", 0.25) * L:
        return None, "前臂朝向鏡頭、方向不可靠"
    return wr + fa * th.get("paddle_reach_forearm", 1.0), ""


def metric_contact_point(kps, valid, t, s, fdir, L, view_factor) -> dict:
    th = thresholds.load()["contact_point"]
    key, name = "contact_point", "擊球點位置"
    k = kps[t]
    torso_c = (k[L_SHOULDER] + k[R_SHOULDER] + k[L_HIP] + k[R_HIP]) / 4
    wrist = k[s["wr"]]
    if np.isnan(torso_c).any() or np.isnan(wrist).any():
        lo_i, hi_i = th["ahead_ideal"][0] * view_factor, th["ahead_ideal"][1] * view_factor
        return _unavailable(key, name, f"拍面在軀幹中心前方 {lo_i:.2f}–{hi_i:.2f} 個軀幹長", "手腕或軀幹")
    paddle, why = estimate_paddle(k, s, L, None if valid is None else valid[t], th)
    basis = "paddle" if paddle is not None else "wrist"
    point = paddle if paddle is not None else wrist
    rng = th["ahead_ideal"] if basis == "paddle" else th.get("wrist_ahead_ideal", [0.3, 1.1])
    lo_i, hi_i = rng[0] * view_factor, rng[1] * view_factor
    tol = th["behind_front_foot_tolerance"] * view_factor
    label = "推估拍面" if basis == "paddle" else "手腕"
    ideal = f"{label}在軀幹中心前方 {lo_i:.2f}–{hi_i:.2f} 個軀幹長，且不落後前腳"

    wrist_offset = float(fdir * (wrist[0] - torso_c[0]) / L)
    offset = float(fdir * (point[0] - torso_c[0]) / L)
    ankles = [a for a in (k[L_ANKLE], k[R_ANKLE]) if not np.isnan(a).any()]
    foot_rel = float("nan")
    if ankles:
        front = max(ankles, key=lambda a: fdir * a[0])
        foot_rel = float(fdir * (point[0] - front[0]) / L)

    if offset < 0:
        score = max(0.0, 55 + offset * 100)
    elif offset < lo_i:
        score = _lerp(offset, 0, lo_i, 60, 100)
    elif offset <= hi_i:
        score = 100
    else:
        score = _lerp(offset, hi_i, hi_i + 0.8, 100, 60)
    behind_foot = not np.isnan(foot_rel) and foot_rel < -tol
    if behind_foot:
        score -= 15

    fb: list[str] = []
    if offset < 0:
        fb.append("擊球點落在身體後方，擊球太晚了！提早完成引拍，在球彈起後就準備好，讓球拍在前腳斜前方與球相遇。")
    elif offset < lo_i:
        fb.append("擊球點偏靠近身體，略晚。試著把擊球點往前移半步，在身體前方完成擊球，更容易控制方向。")
    elif offset <= hi_i:
        fb.append("擊球點位於身體前方的理想區域，時機掌握得很好！")
    else:
        fb.append("擊球點離身體太遠，手臂過度伸展會失去力量與穩定，用小碎步調整距離。")
    if behind_foot:
        fb.append("擊球時球拍明顯落後前腳，可練習「前腳踩出、同時擊球」的節奏。")
    if basis == "wrist":
        fb.append(f"（{why}，這一拍改用手腕位置評估。）")
    joints = [s["wr"], s["el"], L_SHOULDER, R_SHOULDER, L_HIP, R_HIP, L_ANKLE, R_ANKLE]
    conf = confidence_of(valid, slice(t, t + 1), joints)
    measured = f"{label}前方 {offset:.2f} 個軀幹長"
    if basis == "paddle":
        measured += f"（手腕 {wrist_offset:.2f}）"
    return _metric(key, name, score, measured, ideal, fb,
                   {"ahead_of_torso": offset, "basis": basis, "wrist_ahead_of_torso": wrist_offset,
                    "vs_front_foot": foot_rel,
                    "paddle_point": None if paddle is None else [round(float(paddle[0]), 1), round(float(paddle[1]), 1)]},
                   conf)


# --------------------------------------------------------------------------- #
# 指標 4：由低到高軌跡（Topspin）
# --------------------------------------------------------------------------- #
def metric_low_to_high(kps, valid, t, s, fps, view_factor) -> dict:
    ai = thresholds.load()["low_to_high"]["angle_ideal"]
    key, name = "low_to_high", "由低到高軌跡（上旋）"
    ideal = f"擊球前後手腕仰角 {_fmt(ai)}°"
    n = len(kps)
    k5 = five_frame(fps)
    a, b = max(0, t - k5), min(n - 1, t + k5)
    seg = kps[a:b + 1, s["wr"]]
    ok = ~np.isnan(seg).any(axis=1)
    if ok.sum() < 3:
        return _unavailable(key, name, ideal, "手腕")
    seg = seg[ok]
    dx = (seg[-1, 0] - seg[0, 0]) / view_factor
    dy = -(seg[-1, 1] - seg[0, 1])
    xs, ys = seg[:, 0] / view_factor, -seg[:, 1]
    if np.ptp(xs) > 1e-6:
        slope = np.polyfit(xs, ys, 1)[0]
        ang_fit = math.degrees(math.atan(slope * np.sign(dx or 1)))
    else:
        ang_fit = 90.0
    ang_end = math.degrees(math.atan2(dy, abs(dx) + 1e-9))
    angle = 0.5 * ang_fit + 0.5 * ang_end

    if angle < 0:
        score = max(0.0, 40 + angle * 3)
    elif angle < ai[0]:
        score = _lerp(angle, 0, ai[0], 45, 100)
    elif angle <= ai[1]:
        score = 100
    elif angle <= ai[1] + 25:
        score = _lerp(angle, ai[1], ai[1] + 25, 100, 55)
    else:
        score = _lerp(angle, ai[1] + 25, ai[1] + 50, 55, 25)

    fb: list[str] = []
    if angle < 0:
        fb.append(f"揮拍路徑由上往下（{angle:.0f}°），球容易下網或變成切球。引拍時把拍頭降到球的高度以下，再往前上方刷出。")
    elif angle < ai[0]:
        fb.append(f"揮拍軌跡太平（{angle:.0f}°），缺乏上旋，抽球容易出界。想像從膝蓋高度往對側肩膀方向「刷」球。")
    elif angle <= ai[1]:
        fb.append(f"由低到高的揮拍仰角理想（{angle:.0f}°），能產生穩定上旋讓球下墜入界。")
    else:
        fb.append(f"揮拍過度往上（{angle:.0f}°），向前的力量不足，球容易飄高被對手攔截。多一點往前推送。")
    conf = confidence_of(valid, slice(a, b + 1), [s["wr"]])
    return _metric(key, name, score, f"仰角 {angle:.0f}°", ideal, fb,
                   {"swing_elevation_deg": angle, "frames_used": int(ok.sum())}, conf)


# --------------------------------------------------------------------------- #
# 指標 5：手肘空間與隨揮
# --------------------------------------------------------------------------- #
def metric_elbow_follow(kps, valid, t, hi, s, L) -> dict:
    th = thresholds.load()["elbow_follow"]
    ei, fm = th["elbow_ideal"], th["follow_margin_ideal"]
    key, name = "elbow_follow", "手肘空間與隨揮"
    ideal = f"擊球肘角 {_fmt(ei)}°；隨揮手腕高於對側肩"
    k = kps[t]
    elbow_ang = float(joint_angle(k[s["sh"]], k[s["el"]], k[s["wr"]]))
    post = slice(t, hi + 1)
    wy = kps[post, s["wr"], 1]
    osy = kps[post, s["o_sh"], 1]
    if np.isnan(elbow_ang) and np.isnan(wy).all():
        return _unavailable(key, name, ideal, "手肘或手腕")

    fb: list[str] = []
    s_el = 60.0
    if not np.isnan(elbow_ang):
        if elbow_ang < ei[0] - 20:
            s_el = _lerp(elbow_ang, ei[0] - 60, ei[0] - 20, 25, 65)
            fb.append(f"擊球時手肘夾得太緊（{elbow_ang:.0f}°），手臂過度貼身會限制揮拍半徑。讓手肘離開身體約一個拳頭以上的距離。")
        elif elbow_ang < ei[0]:
            s_el = _lerp(elbow_ang, ei[0] - 20, ei[0], 65, 100)
            fb.append(f"手肘角度略小（{elbow_ang:.0f}°），可在擊球時再稍微伸展手臂。")
        elif elbow_ang <= ei[1]:
            s_el = 100
            fb.append(f"擊球時手肘空間充足（{elbow_ang:.0f}°），手臂伸展舒適。")
        else:
            s_el = _lerp(elbow_ang, ei[1], 180, 100, 75)
            fb.append(f"手臂幾乎完全打直（{elbow_ang:.0f}°），保留些微彎曲可以減少手肘負擔並增加控制。")

    margin = float("nan")
    s_ft = 60.0
    if not np.isnan(wy).all() and not np.isnan(osy).all():
        j = int(np.nanargmin(wy))
        oy = osy[j] if not np.isnan(osy[j]) else np.nanmean(osy)
        margin = float((oy - wy[j]) / L)
        if margin >= fm:
            s_ft = 100
            fb.append("隨揮完整，手腕收到對側肩膀上方，揮拍動作有完成。")
        elif margin >= 0:
            s_ft = _lerp(margin, 0, fm, 85, 100)
            fb.append("隨揮剛好到對側肩膀高度，可以再多往上收一點。")
        else:
            s_ft = max(0.0, 80 + margin * 160)
            fb.append("隨揮太短，手腕沒有超過對側肩膀。擊球後讓球拍繼續往前上方延伸，收拍在對側肩膀上方（像要看手錶）。")
    score = 0.6 * s_el + 0.4 * s_ft
    measured = (f"肘角 {elbow_ang:.0f}°／隨揮{'高於' if margin >= 0 else '低於'}對側肩" if not np.isnan(margin)
                else f"肘角 {elbow_ang:.0f}°")
    conf = confidence_of(valid, slice(t, hi + 1), [s["sh"], s["el"], s["wr"], s["o_sh"]])
    return _metric(key, name, score, measured, ideal, fb,
                   {"elbow_angle": elbow_ang, "follow_through_margin": margin}, conf)


# --------------------------------------------------------------------------- #
# 時間序列（前端圖表用）
# --------------------------------------------------------------------------- #
def time_series(kps, t, fps, s, L, span_s: float = 1.0) -> list[dict]:
    n = len(kps)
    a, b = max(0, t - int(round(span_s * fps))), min(n - 1, t + int(round(span_s * fps)))
    knee_d = joint_angle(kps[:, s["hip"]], kps[:, s["knee"]], kps[:, s["ankle"]])
    knee_o = joint_angle(kps[:, s["o_hip"]], kps[:, s["o_knee"]], kps[:, s["o_ankle"]])
    elbow = joint_angle(kps[:, s["sh"]], kps[:, s["el"]], kps[:, s["wr"]])
    sp = np.linalg.norm(np.gradient(kps[:, s["wr"], :], axis=0), axis=1) * fps / L
    hip, sh = rotation_series(kps, L)
    step = max(1, int(round(fps / 60)))  # 高幀率時降採樣，控制資料量
    out = []

    def r(x, nd=1):
        return None if np.isnan(x) else round(float(x), nd)

    for i in range(a, b + 1, step):
        out.append({"frame": i, "t_ms": round((i - t) / fps * 1000), "knee_dominant": r(knee_d[i]),
                    "knee_other": r(knee_o[i]), "elbow": r(elbow[i]), "wrist_speed": r(sp[i], 2),
                    "hip_rot": r(hip[i]), "shoulder_rot": r(sh[i])})
    return out


# --------------------------------------------------------------------------- #
# 總評
# --------------------------------------------------------------------------- #
def grade(total: float) -> tuple[str, str]:
    if total >= 90:
        return "S", "職業級水準"
    if total >= 80:
        return "A", "進階穩定"
    if total >= 70:
        return "B", "中階，仍有提升空間"
    if total >= 60:
        return "C", "基礎成形"
    return "D", "需要調整基本動作"


def _summary(total: float, scored: list[dict]) -> tuple[str, dict]:
    letter, label = grade(total)
    weakest = min(scored, key=lambda m: m["score"])
    strengths = [m["name"] for m in scored if m["score"] >= 85]
    text = f"總分 {total:.0f} 分（{label}）。"
    if strengths:
        text += f"優勢：{'、'.join(strengths)}。"
    if weakest["score"] < 85:
        text += f"最優先改善「{weakest['name']}」：{weakest['feedback'][0]}"
    else:
        text += "各項動作都相當到位，持續保持並增加擊球穩定度！"
    low = [m["name"] for m in scored if m["confidence"]["level"] == "low"]
    if low:
        text += f"（注意：{'、'.join(low)} 的關鍵點多為推算，可信度較低。）"
    return text, weakest


def analyze(kps: np.ndarray, fps: float, handedness: str, view: str, contact: int,
            boxes: Optional[np.ndarray] = None, valid: Optional[np.ndarray] = None,
            with_series: bool = True) -> dict:
    n = len(kps)
    contact = int(max(0, min(n - 1, contact)))
    s = side_indices(handedness)
    half = window_half(fps)
    lo, hi = max(0, contact - half), min(n - 1, contact + half)
    L = torso_length(kps, slice(lo, hi + 1))
    if (math.isnan(L) or L < 5) and boxes is not None and not np.isnan(boxes[lo:hi + 1, 3]).all():
        bb = boxes[lo:hi + 1]
        L = float(np.nanmedian(bb[:, 3] - bb[:, 1])) * 0.3
    if math.isnan(L) or L < 5:
        raise ValueError("無法估算軀幹長度：肩膀或髖部關鍵點不足，請確認球員全身入鏡")
    view_factor = 0.75 if view == "oblique" else 1.0
    fdir = forward_direction(kps, contact, five_frame(fps), s["wr"])

    metrics = [
        metric_lower_body(kps, valid, contact, lo, hi, s, fps),
        metric_kinetic_chain(kps, valid, contact, lo, hi, fps, L),
        metric_contact_point(kps, valid, contact, s, fdir, L, view_factor),
        metric_low_to_high(kps, valid, contact, s, fps, view_factor),
        metric_elbow_follow(kps, valid, contact, hi, s, L),
    ]
    scored = [m for m in metrics if m["score"] is not None]
    if not scored:
        raise ValueError("所有指標都無法量測，請重新拍攝較清楚的影片")
    wsum = sum(m["weight"] for m in scored)
    total = sum(m["score"] * m["weight"] for m in scored) / wsum
    letter, label = grade(total)
    summary, weakest = _summary(total, scored)
    out = {
        "total_score": round(total),
        "grade": letter,
        "grade_label": label,
        "summary": summary,
        "priority": weakest["key"],
        "metrics": metrics,
        "contact_frame": contact,
        "window": {"start": lo, "end": hi, "half_frames": half},
        "forward_direction": fdir,
        "torso_length_px": round(L, 1),
    }
    if with_series:
        out["series"] = time_series(kps, contact, fps, s, L)
    return out


def aggregate(shots: list[dict]) -> dict:
    """多次擊球的總結：各指標平均、總分平均、穩定度（各拍總分標準差換算）。"""
    th = thresholds.load()
    totals = [r["total_score"] for r in shots]
    avg = float(np.mean(totals))
    std = float(np.std(totals)) if len(totals) > 1 else 0.0
    consistency = round(_clamp(100 - std / th["consistency"]["std_for_zero"] * 100)) if len(totals) > 1 else None
    metrics = []
    for i, key in enumerate(METRIC_KEYS):
        ms = [r["metrics"][i] for r in shots]
        vals = [m["score"] for m in ms if m["score"] is not None]
        base = dict(ms[0])
        base["score"] = round(float(np.mean(vals))) if vals else None
        base["per_shot"] = [m["score"] for m in ms]
        # 取最差那一拍的建議作為代表
        worst = min((m for m in ms if m["score"] is not None), key=lambda m: m["score"], default=ms[0])
        base["feedback"], base["measured"], base["values"] = worst["feedback"], worst["measured"], worst["values"]
        levels = [m["confidence"]["level"] for m in ms]
        base["confidence"] = {"level": "low" if "low" in levels else "medium" if "medium" in levels else "high",
                              "ratio": round(float(np.mean([m["confidence"]["ratio"] for m in ms])), 2)}
        metrics.append(base)
    scored = [m for m in metrics if m["score"] is not None]
    letter, label = grade(avg)
    summary, weakest = _summary(avg, scored)
    if len(shots) > 1:
        best = int(np.argmax(totals))
        summary = (f"共 {len(shots)} 次擊球，平均 {avg:.0f} 分，最佳為第 {best + 1} 拍（{totals[best]} 分），"
                   f"穩定度 {consistency} 分。") + summary.split("。", 1)[1]
    return {"total_score": round(avg), "grade": letter, "grade_label": label, "summary": summary,
            "priority": weakest["key"], "metrics": metrics, "consistency": consistency,
            "score_std": round(std, 1), "shot_totals": totals}
