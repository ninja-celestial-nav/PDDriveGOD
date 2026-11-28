"""API 測試（PBD_FAKE_POSE=1：以合成骨架取代 YOLO，不需下載模型）。"""
import os
import subprocess
import tempfile
import time
from pathlib import Path

os.environ["PBD_FAKE_POSE"] = "1"
os.environ.setdefault("PBD_DATA_DIR", tempfile.mkdtemp(prefix="pbd_test_"))

import cv2  # noqa: E402
import numpy as np  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.video import ffmpeg_exe  # noqa: E402

client = TestClient(app)


def _make_video(path: Path, n=130, fps=30, size=(640, 360)):
    w = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, size)
    for i in range(n):
        f = np.zeros((size[1], size[0], 3), np.uint8)
        cv2.circle(f, (20 + (i * 4) % 600, 120), 15, (0, 255, 0), -1)
        w.write(f)
    w.release()


def _upload(n=130):
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "clip.mp4"
        _make_video(src, n)
        with open(src, "rb") as f:
            r = client.post("/api/upload", files={"file": ("clip.mp4", f, "video/mp4")})
    assert r.status_code == 200, r.text
    return r.json()


def _wait(job_id, timeout=120):
    t0 = time.time()
    while time.time() - t0 < timeout:
        j = client.get(f"/api/jobs/{job_id}").json()
        if j["status"] in ("done", "error", "cancelled"):
            return j
        time.sleep(0.2)
    raise TimeoutError


def test_health():
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["ok"] and r.json()["fake_pose"]


def test_reject_bad_extension():
    r = client.post("/api/upload", files={"file": ("a.avi", b"xx", "video/avi")})
    assert r.status_code == 400


def test_upload_transcodes_to_h264():
    body = _upload()
    assert body["frame_count"] >= 120 and abs(body["fps"] - 30) < 0.5
    pv = client.get(body["preview_url"])
    assert pv.status_code == 200
    with tempfile.NamedTemporaryFile(suffix=".mp4") as tf:
        tf.write(pv.content)
        tf.flush()
        probe = subprocess.run([ffmpeg_exe(), "-i", tf.name], capture_output=True, text=True).stderr
    assert "h264" in probe


def test_full_flow_shots_analyze_history_compare():
    v = _upload(n=130)
    j = _wait(client.post(f"/api/videos/{v['video_id']}/shots", json={"handedness": "right"}).json()["id"])
    assert j["status"] == "done", j
    found = j["result"]["shots"]
    assert len(found) == 2

    j = _wait(client.post(f"/api/videos/{v['video_id']}/analyze",
                          json={"handedness": "right", "view": "side", "quality": "fast"}).json()["id"])
    assert j["status"] == "done", j
    r = j["result"]
    assert len(r["shots"]) == 2 and r["consistency"] is not None
    assert len(r["metrics"]) == 5 and r["shots"][0]["series"]
    vid = client.get(r["video_url"])
    assert vid.status_code == 200 and len(vid.content) > 1000

    hist = client.get("/api/history").json()["items"]
    assert any(h["id"] == r["history_id"] for h in hist)
    # 手動指定單一擊球幀
    j2 = _wait(client.post(f"/api/videos/{v['video_id']}/analyze",
                           json={"handedness": "right", "quality": "fast",
                                 "contact_frames": [found[0]["contact_frame"]]}).json()["id"])
    assert j2["status"] == "done" and len(j2["result"]["shots"]) == 1
    # 設為示範並比較
    assert client.patch(f"/api/history/{j2['id']}", json={"is_demo": True}).json()["is_demo"]
    jc = _wait(client.post("/api/compare", json={"a": r["history_id"], "b": j2["id"]}).json()["id"])
    assert jc["status"] == "done", jc
    assert len(jc["result"]["diff"]) == 5
    assert client.get(jc["result"]["video_url"]).status_code == 200
    assert client.delete(f"/api/history/{j2['id']}").json()["ok"]


def test_cancel_and_sse():
    v = _upload(n=60)
    job = client.post(f"/api/videos/{v['video_id']}/analyze", json={"quality": "fast"}).json()
    with client.stream("GET", f"/api/jobs/{job['id']}/events") as s:
        first = next(line for line in s.iter_lines() if line.startswith("data:"))
    assert '"id"' in first
    client.post(f"/api/jobs/{job['id']}/cancel")
    j = _wait(job["id"])
    assert j["status"] in ("cancelled", "done")


def test_storage_cleanup():
    _upload(n=40)
    before = client.get("/api/storage").json()
    assert before["uploads_mb"] >= 0
    r = client.post("/api/storage/cleanup", json={"max_age_days": 0}).json()
    assert r["removed"] >= 1


def test_password_protection(monkeypatch):
    from app import config

    monkeypatch.setattr(config, "ACCESS_PASSWORD", "s3cret")
    assert client.get("/api/health").status_code == 200  # 健康檢查不需登入
    assert client.get("/api/auth/status").json() == {"required": True, "ok": False}
    assert client.get("/api/history").status_code == 401
    assert client.post("/api/auth/login", json={"password": "wrong"}).status_code == 401
    token = client.post("/api/auth/login", json={"password": "s3cret"}).json()["token"]
    client.cookies.clear()
    assert client.get("/api/history", headers={"X-PBD-Token": token}).status_code == 200
    assert client.get(f"/api/history?t={token}").status_code == 200
    assert client.get("/api/auth/status", headers={"X-PBD-Token": token}).json()["ok"] is True
    monkeypatch.setattr(config, "ACCESS_PASSWORD", "")
    assert client.get("/api/history").status_code == 200
