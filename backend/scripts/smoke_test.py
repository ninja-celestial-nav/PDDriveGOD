"""端到端煙霧測試：上傳影片 → 分析 → 下載標註影片。

用法（後端需先啟動於 http://127.0.0.1:8000）：
    python scripts/smoke_test.py 你的影片.mp4 [--hand right|left] [--view side|oblique] [--contact 幀號]
"""
import argparse
import json
import sys
import time
import urllib.request
from pathlib import Path
from uuid import uuid4

BASE = "http://127.0.0.1:8000"


def post_json(url, data):
    req = urllib.request.Request(url, data=json.dumps(data).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req))


def upload(path: Path):
    boundary = uuid4().hex
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{path.name}\"\r\n"
            f"Content-Type: video/mp4\r\n\r\n").encode() + path.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(f"{BASE}/api/upload", data=body, method="POST",
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    return json.load(urllib.request.urlopen(req))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video", type=Path)
    ap.add_argument("--hand", default="right")
    ap.add_argument("--view", default="side")
    ap.add_argument("--contact", type=int, default=None)
    a = ap.parse_args()

    print("健康檢查：", json.load(urllib.request.urlopen(f"{BASE}/api/health")))
    info = upload(a.video)
    print(f"上傳完成：{info['video_id']}  {info['width']}x{info['height']} @ {info['fps']}fps, {info['frame_count']} 幀")
    job = post_json(f"{BASE}/api/videos/{info['video_id']}/analyze",
                    {"handedness": a.hand, "view": a.view, "contact_frame": a.contact})
    last = None
    while True:
        j = json.load(urllib.request.urlopen(f"{BASE}/api/jobs/{job['id']}"))
        if j["message"] != last:
            print(f"  [{j['progress'] * 100:5.1f}%] {j['message']}")
            last = j["message"]
        if j["status"] in ("done", "error"):
            break
        time.sleep(0.5)
    if j["status"] == "error":
        print("分析失敗：", j["error"])
        sys.exit(1)
    r = j["result"]
    print(f"\n總分 {r['total_score']}（{r['grade']} {r['grade_label']}），擊球幀 {r['contact_frame']}（{r['contact_source']}）")
    for m in r["metrics"]:
        print(f"  - {m['name']}: {m['score']} 分｜{m['measured']}｜理想 {m['ideal']}")
        for f in m["feedback"]:
            print(f"      · {f}")
    out = Path("annotated_output.mp4")
    out.write_bytes(urllib.request.urlopen(BASE + r["video_url"]).read())
    print(f"\n標註影片已存到 {out.resolve()}（{out.stat().st_size / 1e6:.1f} MB）")


if __name__ == "__main__":
    main()
