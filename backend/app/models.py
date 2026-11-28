"""YOLO 模型管理：延遲載入、首次使用自動下載並回報進度。"""
from __future__ import annotations

import threading
import urllib.request
from pathlib import Path
from typing import Callable, Optional

from . import config

ProgressCb = Callable[[str, float, str], None]  # (stage, fraction 0-1, message)


class ModelManager:
    def __init__(self) -> None:
        self._models: dict[str, object] = {}
        self._lock = threading.Lock()
        self.status = {"state": "idle", "progress": 0.0, "message": "", "model": None}

    @staticmethod
    def path(name: str) -> Path:
        return config.MODELS_DIR / name

    def info(self) -> dict:
        names = sorted(set(config.POSE_MODELS.values()) | {config.DET_MODEL})
        return {
            "models": {n: {"downloaded": self.path(n).exists(), "loaded": n in self._models} for n in names},
            "pose_models": config.POSE_MODELS,
            # 相容舊版前端欄位
            "model": config.POSE_MODELS["accurate"],
            "downloaded": self.path(config.POSE_MODELS["accurate"]).exists(),
            "loaded": config.POSE_MODELS["accurate"] in self._models,
            **self.status,
        }

    def _set(self, state: str, progress: float, message: str, name: str, cb: Optional[ProgressCb]) -> None:
        self.status = {"state": state, "progress": progress, "message": message, "model": name}
        if cb:
            cb("model", progress, message)

    def _download(self, name: str, cb: Optional[ProgressCb]) -> None:
        dest = self.path(name)
        tmp = dest.with_suffix(".part")
        try:
            self._set("downloading", 0.0, f"首次使用，正在下載 {name} …", name, cb)
            with urllib.request.urlopen(f"{config.ASSET_BASE}/{name}", timeout=30) as resp, open(tmp, "wb") as f:
                total = int(resp.headers.get("Content-Length") or 0)
                done = 0
                while chunk := resp.read(1 << 16):
                    f.write(chunk)
                    done += len(chunk)
                    if total:
                        self._set("downloading", done / total,
                                  f"下載 {name}：{done / 1e6:.1f} / {total / 1e6:.1f} MB", name, cb)
            tmp.replace(dest)
            return
        except Exception as e:  # noqa: BLE001
            tmp.unlink(missing_ok=True)
            err: Exception = e
        try:  # 退回 Ultralytics 內建下載器
            self._set("downloading", 0.0, f"改用 Ultralytics 下載器下載 {name} …", name, cb)
            from ultralytics.utils.downloads import attempt_download_asset

            attempt_download_asset(str(dest))
            if dest.exists():
                return
        except Exception as e:  # noqa: BLE001
            err = e
        raise RuntimeError(f"模型 {name} 下載失敗：{err}")

    def get(self, name: str, cb: Optional[ProgressCb] = None):
        with self._lock:
            if name in self._models:
                return self._models[name]
            if not self.path(name).exists():
                self._download(name, cb)
            self._set("loading", 1.0, f"載入 {name} …", name, cb)
            from ultralytics import YOLO

            self._models[name] = YOLO(str(self.path(name)))
            self._set("ready", 1.0, f"{name} 已就緒", name, cb)
            return self._models[name]


MODELS = ModelManager()
