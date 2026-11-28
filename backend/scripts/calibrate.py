"""評分門檻校準工具：用你標記過的真實影片，重新計算 thresholds.json 的理想區間與權重。

用法（在 backend/ 目錄下）：
    python scripts/calibrate.py labels.csv                 # 產生建議（不覆寫）
    python scripts/calibrate.py labels.csv --apply         # 套用到 app/thresholds.json（自動備份）

labels.csv 欄位（第一列為標題）：
    video,handedness,view,label,score,contact_frames
    clips/coach1.mp4,right,side,good,92,
    clips/me_0301.mov,right,oblique,bad,61,68;171;279
  - label：good / bad（可留空）
  - score：教練給的 0–100 分（可留空）
  - contact_frames：分號分隔的擊球幀；留空則自動偵測

建議至少 10–20 段影片、good 與 bad 各半。輸出：
  - calibration_report.md：每個量測值在 good / bad 組的分布、區分度（Cohen's d）、與教練分數的相關
  - thresholds.calibrated.json：建議的新門檻
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import shutil
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import biomech, config, shots, thresholds  # noqa: E402
from app.main import _two_stage, coarse_pose, fine_pose  # noqa: E402
from app.pose import Ctx, clean_keypoints  # noqa: E402
from app.video import normalize_video  # noqa: E402

# 量測值 → (指標, values 欄位, thresholds 路徑)
RAW = {
    "min_knee_angle": ("lower_body", "min_knee_angle", ("lower_body", "load_ideal")),
    "knee_extension": ("lower_body", "knee_extension", ("lower_body", "extension_ideal")),
    "lag_ms": ("kinetic_chain", "lag_ms", ("kinetic_chain", "lag_ideal_ms")),
    "separation_deg": ("kinetic_chain", "separation_deg", ("kinetic_chain", "separation_ideal_deg")),
    "contact_ahead_of_torso": ("contact_point", "ahead_of_torso", ("contact_point", "ahead_ideal")),  # 推估拍面
    "wrist_ahead_of_torso": ("contact_point", "wrist_ahead_of_torso", ("contact_point", "wrist_ahead_ideal")),
    "swing_elevation_deg": ("low_to_high", "swing_elevation_deg", ("low_to_high", "angle_ideal")),
    "elbow_angle": ("elbow_follow", "elbow_angle", ("elbow_follow", "elbow_ideal")),
}


def analyze_video(path: Path, hand: str, view: str, contacts: list[int] | None, quality: str) -> list[dict]:
    key = hashlib.md5(f"{path.resolve()}:{path.stat().st_mtime}".encode()).hexdigest()[:12]
    d = config.UPLOAD_DIR / f"calib{key}"
    d.mkdir(parents=True, exist_ok=True)
    if not (d / "video.mp4").exists():
        normalize_video(path, d / "video.mp4")
    ctx = Ctx(cb=lambda s, f, m: print(f"\r    {m[:60]:<60}", end="", flush=True))
    coarse = coarse_pose(d, quality, ctx)
    k0, _ = clean_keypoints(coarse.keypoints, coarse.fps)
    if not contacts:
        contacts = [s["contact_frame"] for s in shots.detect_shots(d / "video.mp4", k0, coarse.fps, hand, ctx)]
    track = fine_pose(d, coarse, contacts, ctx) if _two_stage(d, quality) else coarse
    kps, valid = clean_keypoints(track.keypoints, track.fps)
    print()
    out = []
    for c in contacts:
        try:
            out.append(biomech.analyze(kps, track.fps, hand, view, c, track.boxes, valid, with_series=False))
        except ValueError as e:
            print(f"    第 {c} 幀略過：{e}")
    return out


def cohens_d(a: list[float], b: list[float]) -> float:
    if len(a) < 2 or len(b) < 2:
        return float("nan")
    s = np.sqrt(((len(a) - 1) * np.var(a, ddof=1) + (len(b) - 1) * np.var(b, ddof=1)) / (len(a) + len(b) - 2))
    return float((np.mean(a) - np.mean(b)) / s) if s > 0 else float("nan")


def spearman(x: list[float], y: list[float]) -> float:
    if len(x) < 3:
        return float("nan")
    rx, ry = np.argsort(np.argsort(x)), np.argsort(np.argsort(y))
    return float(np.corrcoef(rx, ry)[0, 1])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csv", type=Path)
    ap.add_argument("--apply", action="store_true", help="覆寫 app/thresholds.json（會先備份）")
    ap.add_argument("--quality", default="accurate", choices=["fast", "accurate"])
    ap.add_argument("--low", type=float, default=15, help="good 組取的下百分位（預設 15）")
    ap.add_argument("--high", type=float, default=85, help="good 組取的上百分位（預設 85）")
    a = ap.parse_args()

    rows = list(csv.DictReader(open(a.csv, encoding="utf-8-sig")))
    base = a.csv.parent
    samples = []  # 每拍一筆
    for i, r in enumerate(rows, 1):
        p = Path(r["video"])
        p = p if p.is_absolute() else base / p
        print(f"[{i}/{len(rows)}] {p.name}")
        cf = [int(x) for x in (r.get("contact_frames") or "").replace(",", ";").split(";") if x.strip()]
        for res in analyze_video(p, r.get("handedness") or "right", r.get("view") or "side", cf or None, a.quality):
            vals = {m["key"]: m for m in res["metrics"]}
            raw = {k: vals[mk]["values"].get(f) for k, (mk, f, _) in RAW.items() if mk in vals}
            samples.append({"video": p.name, "label": (r.get("label") or "").strip().lower(),
                            "score": float(r["score"]) if (r.get("score") or "").strip() else None,
                            "raw": raw, "metric_scores": {k: v["score"] for k, v in vals.items()},
                            "total": res["total_score"]})
    if not samples:
        sys.exit("沒有可用的擊球樣本")

    th = json.loads(json.dumps(thresholds.load()))
    good = [s for s in samples if s["label"] == "good"]
    bad = [s for s in samples if s["label"] == "bad"]
    scored = [s for s in samples if s["score"] is not None]
    lines = ["# 評分門檻校準報告", "",
             f"樣本：{len(rows)} 段影片、{len(samples)} 拍（good {len(good)}、bad {len(bad)}、有教練分數 {len(scored)}）", "",
             "| 量測值 | good 中位數 | bad 中位數 | Cohen's d | 目前理想區間 | 建議理想區間 |",
             "| --- | --- | --- | --- | --- | --- |"]
    for k, (mk, f, path) in RAW.items():
        g = [s["raw"][k] for s in good if s["raw"].get(k) is not None]
        b = [s["raw"][k] for s in bad if s["raw"].get(k) is not None]
        cur = th[path[0]][path[1]]
        sug = cur
        if len(g) >= 8:
            lo, hi = np.percentile(g, [a.low, a.high])
            nd = 2 if k.endswith("ahead_of_torso") else 0
            sug = [round(float(lo), nd), round(float(hi), nd)]
            th[path[0]][path[1]] = sug
        lines.append(f"| {k} | {np.median(g) if g else float('nan'):.2f} | {np.median(b) if b else float('nan'):.2f} | "
                     f"{cohens_d(g, b):.2f} | {cur} | {sug} |")

    if len(scored) >= 5:
        lines += ["", "## 各指標分數與教練分數的相關（Spearman）", "", "| 指標 | 相關係數 | 建議權重 |", "| --- | --- | --- |"]
        corr = {}
        for mk in biomech.METRIC_KEYS:
            pairs = [(s["metric_scores"][mk], s["score"]) for s in scored if s["metric_scores"].get(mk) is not None]
            corr[mk] = spearman([p[0] for p in pairs], [p[1] for p in pairs]) if len(pairs) >= 5 else float("nan")
        pos = {k: max(0.05, v) for k, v in corr.items() if not np.isnan(v)}
        if len(pos) == len(biomech.METRIC_KEYS):
            tot = sum(pos.values())
            th["weights"] = {k: round(v / tot, 3) for k, v in pos.items()}
        for k in biomech.METRIC_KEYS:
            lines.append(f"| {k} | {corr[k]:.2f} | {th['weights'][k]} |")
        totals = [s["total"] for s in scored]
        lines += ["", f"目前總分與教練分數相關：{spearman(totals, [s['score'] for s in scored]):.2f}"]
    else:
        lines += ["", "（教練分數少於 5 筆，權重維持不變）"]

    th["version"] = f"calibrated-{len(samples)}shots"
    out = Path(__file__).resolve().parent.parent / "thresholds.calibrated.json"
    out.write_text(json.dumps(th, ensure_ascii=False, indent=2), encoding="utf-8")
    report = Path("calibration_report.md")
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print(f"\n建議門檻：{out}\n報告：{report.resolve()}")
    if len(good) < 8:
        print("⚠️ good 樣本少於 8 拍，理想區間維持原值（樣本太少會過度擬合）。")
    if a.apply:
        shutil.copy(config.THRESHOLDS_FILE, config.THRESHOLDS_FILE.with_suffix(".json.bak"))
        shutil.copy(out, config.THRESHOLDS_FILE)
        print(f"已套用到 {config.THRESHOLDS_FILE}（舊檔備份為 .json.bak），重新啟動後端後生效。")


if __name__ == "__main__":
    main()
