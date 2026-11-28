"""全域設定與路徑（皆可用環境變數覆寫）。"""
from __future__ import annotations

import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BACKEND_DIR.parent
DATA_DIR = Path(os.environ.get("PBD_DATA_DIR", BACKEND_DIR / "data"))
UPLOAD_DIR = DATA_DIR / "uploads"
HISTORY_DIR = DATA_DIR / "history"
COMPARE_DIR = DATA_DIR / "compare"
HISTORY_DB = DATA_DIR / "history.db"
MODELS_DIR = Path(os.environ.get("PBD_MODELS_DIR", BACKEND_DIR / "models"))
FONTS_DIR = MODELS_DIR / "fonts"
FRONTEND_DIST = ROOT_DIR / "frontend" / "dist"
THRESHOLDS_FILE = Path(os.environ.get("PBD_THRESHOLDS", Path(__file__).with_name("thresholds.json")))

ASSET_BASE = "https://github.com/ultralytics/assets/releases/download/v8.3.0"
# 分析品質 → 姿態模型
POSE_MODELS = {
    "fast": os.environ.get("PBD_MODEL_FAST", "yolo11s-pose.pt"),
    "accurate": os.environ.get("PBD_MODEL", "yolo11m-pose.pt"),
}
# 球 / 球拍偵測（COCO：32 sports ball、38 tennis racket）
DET_MODEL = os.environ.get("PBD_DET_MODEL", "yolo11s.pt")
BALL_CLASS, RACKET_CLASS = 32, 38

# 推論裝置：留空讓 Ultralytics 自動選擇（有 CUDA 用 GPU）；可設 "cpu"、"0"、"mps"
DEVICE = os.environ.get("PBD_DEVICE") or None

ALLOWED_EXTS = {".mp4", ".mov"}
MAX_UPLOAD_MB = int(os.environ.get("PBD_MAX_UPLOAD_MB", "500"))
MAX_EDGE = int(os.environ.get("PBD_MAX_EDGE", "1280"))
# 保留原始幀率（含 120/240fps 慢動作）；只在超過此上限時降幀
MAX_FPS = float(os.environ.get("PBD_MAX_FPS", "240"))
# 兩階段分析：精準模型只跑每次擊球前後這麼多秒
SEGMENT_PAD_S = float(os.environ.get("PBD_SEGMENT_PAD", "0.9"))
# 影片短於此秒數時直接整段用精準模型，不做兩階段
TWO_STAGE_MIN_S = float(os.environ.get("PBD_TWO_STAGE_MIN_S", "4"))

KP_CONF_THRESHOLD = 0.5  # 關鍵點信心度門檻

# 暫存清理：上傳影片與快取保留天數（歷史紀錄不受影響）
RETENTION_DAYS = float(os.environ.get("PBD_RETENTION_DAYS", "7"))

# 測試用：以合成骨架取代 YOLO（CI / E2E 測試不需下載模型）
FAKE_POSE = os.environ.get("PBD_FAKE_POSE") == "1"

CORS_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:4173",
    "http://127.0.0.1:4173",
]

for d in (UPLOAD_DIR, HISTORY_DIR, COMPARE_DIR, MODELS_DIR):
    d.mkdir(parents=True, exist_ok=True)

# 存取密碼（部署到公開網址時使用）；未設定則不需登入（本機預設）
ACCESS_PASSWORD = os.environ.get("PBD_ACCESS_PASSWORD", "")
