"""影片轉檔（H.264）與標註影片繪製（中文標註、多拍標記）。

瀏覽器（Chrome）無法播放 OpenCV 預設的 mp4v 編碼，因此所有輸出都經由
imageio-ffmpeg 內附的 ffmpeg 以 libx264 + yuv420p + faststart 編碼。
"""
from __future__ import annotations

import subprocess
from functools import lru_cache
from pathlib import Path
from typing import Callable, Optional

import cv2
import imageio_ffmpeg
import numpy as np

from . import config
from .fonts import find_font
from .pose import SKELETON, probe_video


def ffmpeg_exe() -> str:
    return imageio_ffmpeg.get_ffmpeg_exe()


def true_fps(src: Path) -> float:
    """以「總幀數 / 總時長」計算平均幀率，正確處理手機的可變幀率（VFR）影片。"""
    try:
        frames, secs = imageio_ffmpeg.count_frames_and_secs(str(src))
        if frames > 0 and secs > 0:
            fps = frames / secs
            for std in (23.976, 24, 25, 29.97, 30, 48, 50, 59.94, 60, 100, 119.88, 120, 240):
                if abs(fps - std) / std < 0.015:
                    return float(std)
            return round(fps, 3)
    except Exception:  # noqa: BLE001
        pass
    return probe_video(src)["fps"]


def normalize_video(src: Path, dst: Path) -> dict:
    """轉成固定幀率 H.264 MP4（保留原始幀率，含 120/240fps 慢動作）。

    之後的預覽、逐幀定位與 YOLO 分析都用這份檔案，確保「第 N 幀」在前後端一致。
    """
    fps = round(min(true_fps(src), config.MAX_FPS), 3)
    scale = (f"scale='if(gt(iw,ih),min({config.MAX_EDGE},iw),-2)':'if(gt(iw,ih),-2,min({config.MAX_EDGE},ih))',"
             "scale=trunc(iw/2)*2:trunc(ih/2)*2")
    cmd = [ffmpeg_exe(), "-y", "-loglevel", "error", "-i", str(src),
           "-vf", scale, "-r", str(fps), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
           "-pix_fmt", "yuv420p", "-an", "-movflags", "+faststart", str(dst)]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0 or not dst.exists():
        raise ValueError(f"影片轉檔失敗：{proc.stderr.strip()[-300:]}")
    out = probe_video(dst)
    out["fps"] = fps
    out["source_fps"] = round(true_fps(src), 3)
    return out


class H264Writer:
    """透過 ffmpeg stdin 寫入 BGR 影格，輸出瀏覽器相容 H.264 MP4。"""

    def __init__(self, path: Path, width: int, height: int, fps: float):
        self.w, self.h = width - width % 2, height - height % 2
        cmd = [ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24",
               "-s", f"{self.w}x{self.h}", "-r", str(fps), "-i", "-",
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
               "-movflags", "+faststart", str(path)]
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)

    def write(self, frame: np.ndarray) -> None:
        assert self.proc.stdin is not None
        self.proc.stdin.write(np.ascontiguousarray(frame[: self.h, : self.w]).tobytes())

    def close(self) -> None:
        assert self.proc.stdin is not None
        self.proc.stdin.close()
        err = self.proc.stderr.read().decode() if self.proc.stderr else ""
        if self.proc.wait() != 0:
            raise RuntimeError(f"H.264 編碼失敗：{err[-300:]}")

    def abort(self) -> None:
        try:
            self.proc.kill()
        except Exception:  # noqa: BLE001
            pass


# --------------------------------------------------------------------------- #
# 文字（中文用 PIL，沒有字型時退回英文 + OpenCV）
# --------------------------------------------------------------------------- #
ACCENT = (80, 255, 170)   # 螢光綠 (BGR)
CYAN = (255, 220, 0)
HILITE = (0, 215, 255)    # 擊球黃
ORANGE = (40, 150, 255)
WHITE = (245, 245, 245)
FONT = cv2.FONT_HERSHEY_SIMPLEX


@lru_cache(maxsize=16)
def _pil_font(size: int):
    path = find_font()
    if not path:
        return None
    from PIL import ImageFont

    try:
        return ImageFont.truetype(path, size)
    except Exception:  # noqa: BLE001
        return None


class TextLayer:
    """收集一幀的所有文字，最後一次性繪製（中文 → PIL；無字型 → 英文 OpenCV）。"""

    def __init__(self, unit: float):
        self.items: list[tuple[str, str, tuple[int, int], float, tuple, bool]] = []
        self.unit = unit

    def add(self, zh: str, en: str, org: tuple[int, int], scale: float, color, box: bool = True) -> None:
        self.items.append((zh, en, org, scale, color, box))

    def render(self, img: np.ndarray) -> np.ndarray:
        if not self.items:
            return img
        if _pil_font(20) is None:
            for _, en, (x, y), sc, color, box in self.items:
                cvs = sc * 0.03
                th = max(1, int(round(sc / 18)))
                (tw, tht), _ = cv2.getTextSize(en, FONT, cvs, th)
                if box:
                    cv2.rectangle(img, (x - 4, y - 4), (x + tw + 4, y + tht + 6), (20, 20, 20), -1)
                cv2.putText(img, en, (x, y + tht), FONT, cvs, color, th, cv2.LINE_AA)
            return img
        from PIL import Image, ImageDraw

        pil = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
        draw = ImageDraw.Draw(pil)
        for zh, _, (x, y), sc, color, box in self.items:
            font = _pil_font(max(10, int(round(sc))))
            rgb = (color[2], color[1], color[0])
            l, t, r, b = draw.textbbox((x, y), zh, font=font)
            if box:
                draw.rounded_rectangle((l - 6, t - 4, r + 6, b + 4), radius=6, fill=(18, 18, 22))
            draw.text((x, y), zh, font=font, fill=rgb, stroke_width=0 if box else max(2, int(sc / 12)),
                      stroke_fill=(0, 0, 0))
        return cv2.cvtColor(np.asarray(pil), cv2.COLOR_RGB2BGR)


def _pt(p) -> Optional[tuple[int, int]]:
    if p is None or np.isnan(p).any():
        return None
    return int(round(p[0])), int(round(p[1]))


def _angle(a, b, c) -> float:
    ba, bc = a - b, c - b
    cos = np.dot(ba, bc) / (np.linalg.norm(ba) * np.linalg.norm(bc) + 1e-9)
    return float(np.degrees(np.arccos(np.clip(cos, -1, 1))))


def draw_skeleton(img: np.ndarray, k: np.ndarray, side: dict, lw: int, color=CYAN, arm_color=ACCENT,
                  joint_color=WHITE, alpha: float = 0.85) -> np.ndarray:
    overlay = img.copy()
    arm = {side["wr"], side["el"], side["sh"]}
    for a, b in SKELETON:
        pa, pb = _pt(k[a]), _pt(k[b])
        if pa and pb:
            cv2.line(overlay, pa, pb, (230, 230, 230), lw + 2, cv2.LINE_AA)
            cv2.line(overlay, pa, pb, arm_color if a in arm and b in arm else color, lw, cv2.LINE_AA)
    for j in range(17):
        p = _pt(k[j])
        if p:
            cv2.circle(overlay, p, lw + 2, (25, 25, 25), -1, cv2.LINE_AA)
            cv2.circle(overlay, p, lw + 1, HILITE if j == side["wr"] else joint_color, -1, cv2.LINE_AA)
    return cv2.addWeighted(overlay, alpha, img, 1 - alpha, 0)


def draw_trail(img: np.ndarray, kps: np.ndarray, i: int, wr: int, trail_len: int, lw: int) -> np.ndarray:
    start = max(0, i - trail_len)
    pts = [(_pt(kps[j, wr]), j) for j in range(start, i + 1)]
    pts = [(p, j) for p, j in pts if p]
    trail = img.copy()
    for (p1, j1), (p2, _) in zip(pts, pts[1:]):
        t = (j1 - start) / max(1, i - start)
        color = (int(255 * (1 - t)), int(120 + 135 * t), int(60 + 195 * t))
        cv2.line(trail, p1, p2, color, max(1, int(lw * (0.5 + 2.0 * t))), cv2.LINE_AA)
    return cv2.addWeighted(trail, 0.9, img, 0.1, 0)


def _paddle_point(shot: dict) -> Optional[tuple[int, int]]:
    """擊球點指標推估的拍面中心（若有）。"""
    for m in shot.get("metrics", []):
        if m.get("key") == "contact_point":
            return _pt((m.get("values") or {}).get("paddle_point"))
    return None


def render_annotated(src: Path, dst: Path, kps: np.ndarray, shots: list[dict], side: dict, fps: float,
                     progress: Optional[Callable[[float], None]] = None) -> None:
    """shots: [{contact_frame, window: {start, end}, total_score}]"""
    info = probe_video(src)
    w, h = info["width"], info["height"]
    n_kp = len(kps)
    unit = max(1.0, min(w, h) / 720.0)
    lw = max(2, int(round(3 * unit)))
    trail_len = max(8, int(round(fps * 0.6)))
    flash = max(2, int(round(fps * 0.1)))
    shots = sorted(shots, key=lambda s: s["contact_frame"])
    contacts = [s["contact_frame"] for s in shots]
    cap = cv2.VideoCapture(str(src))
    writer = H264Writer(dst, w, h, fps)
    wr, el, sh = side["wr"], side["el"], side["sh"]
    try:
        i = 0
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if i >= n_kp:
                writer.write(frame)
                i += 1
                continue
            k = kps[i]
            text = TextLayer(unit)
            frame = draw_skeleton(frame, k, side, lw)
            frame = draw_trail(frame, kps, i, wr, trail_len, lw)

            # 目前所屬的擊球（最接近者）
            si = int(np.argmin([abs(i - c) for c in contacts])) if contacts else -1
            shot = shots[si] if si >= 0 else None

            # 已發生的擊球點標記
            for s in shots:
                c = s["contact_frame"]
                nxt = next((x["window"]["start"] for x in shots if x["contact_frame"] > c), n_kp)
                cp = _pt(kps[c, wr]) if c < n_kp else None
                pp = _paddle_point(s)
                if cp and c <= i < nxt:
                    if pp:  # 推估拍面中心：手腕 → 拍面連線，拍面畫圓圈
                        cv2.line(frame, cp, pp, HILITE, max(1, lw - 2), cv2.LINE_AA)
                        cv2.circle(frame, cp, int(5 * unit), HILITE, -1, cv2.LINE_AA)
                        cv2.circle(frame, pp, int(10 * unit), HILITE, max(2, lw - 1), cv2.LINE_AA)
                        cp = pp
                    else:
                        cv2.circle(frame, cp, int(10 * unit), HILITE, max(2, lw - 1), cv2.LINE_AA)
                    text.add("擊球點", "CONTACT", (cp[0] + int(12 * unit), cp[1] - int(30 * unit)), 18 * unit,
                             HILITE, box=False)

            # 即時角度
            pe, ps, pw = k[el], k[sh], k[wr]
            if not (np.isnan(pe).any() or np.isnan(ps).any() or np.isnan(pw).any()):
                p = _pt(pe)
                a = _angle(ps, pe, pw)
                text.add(f"手肘 {a:.0f}°", f"Elbow {a:.0f} deg", (p[0] + int(12 * unit), p[1] - int(10 * unit)),
                         18 * unit, ACCENT)
            for kn, hp_, an in ((side["knee"], side["hip"], side["ankle"]),
                                (side["o_knee"], side["o_hip"], side["o_ankle"])):
                pk, ph, pa = k[kn], k[hp_], k[an]
                if not (np.isnan(pk).any() or np.isnan(ph).any() or np.isnan(pa).any()):
                    p = _pt(pk)
                    a = _angle(ph, pk, pa)
                    text.add(f"膝 {a:.0f}°", f"Knee {a:.0f}", (p[0] + int(12 * unit), p[1] - int(10 * unit)),
                             16 * unit, CYAN)

            # 階段 HUD
            if shot is None:
                phase = ("準備", "READY", WHITE)
            else:
                c, ws, we = shot["contact_frame"], shot["window"]["start"], shot["window"]["end"]
                if i < ws:
                    phase = ("準備", "READY", WHITE)
                elif i < c:
                    phase = ("引拍", "BACKSWING", CYAN)
                elif i == c:
                    phase = ("擊球！", "IMPACT", HILITE)
                elif i <= we:
                    phase = ("隨揮", "FOLLOW-THROUGH", ACCENT)
                else:
                    phase = ("收拍", "FINISH", WHITE)
            text.add(phase[0], phase[1], (int(16 * unit), int(14 * unit)), 30 * unit, phase[2])
            if shot is not None:
                dt = (i - shot["contact_frame"]) / fps * 1000
                label = f"第 {si + 1} 拍"
                if shot.get("total_score") is not None:
                    label += f" · {shot['total_score']} 分"
                text.add(f"{label}   t = {dt:+.0f} ms   第 {i} 幀",
                         f"Shot {si + 1}  t = {dt:+.0f} ms  frame {i}", (int(16 * unit), int(58 * unit)),
                         17 * unit, WHITE)

            # 擊球幀高亮
            if shot is not None and abs(i - shot["contact_frame"]) <= flash:
                alpha = 1.0 - abs(i - shot["contact_frame"]) / (flash + 1)
                border = frame.copy()
                cv2.rectangle(border, (0, 0), (w - 1, h - 1), HILITE, int(14 * unit))
                frame = cv2.addWeighted(border, alpha, frame, 1 - alpha, 0)
                if i == shot["contact_frame"]:
                    text.add("擊球瞬間！", "IMPACT!", (int(w * 0.38), int(h * 0.08)), 54 * unit, HILITE, box=False)

            # 時間軸
            bar_y = h - int(14 * unit)
            x0, x1 = int(16 * unit), w - int(16 * unit)
            cv2.line(frame, (x0, bar_y), (x1, bar_y), (90, 90, 90), max(2, lw), cv2.LINE_AA)

            def to_x(f):
                return int(x0 + (x1 - x0) * f / max(1, n_kp - 1))

            for s in shots:
                cv2.line(frame, (to_x(s["window"]["start"]), bar_y), (to_x(s["window"]["end"]), bar_y), CYAN,
                         max(3, lw + 1), cv2.LINE_AA)
                cv2.circle(frame, (to_x(s["contact_frame"]), bar_y), int(6 * unit), HILITE, -1, cv2.LINE_AA)
            cv2.circle(frame, (to_x(i), bar_y), int(4 * unit), WHITE, -1, cv2.LINE_AA)

            frame = text.render(frame)
            writer.write(frame)
            i += 1
            if progress and i % 5 == 0:
                progress(min(1.0, i / max(1, info["frame_count"])))
        writer.close()
    except BaseException:
        writer.abort()
        raise
    finally:
        cap.release()
