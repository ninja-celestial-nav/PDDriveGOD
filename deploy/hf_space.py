"""把這個 repo 同步成 Hugging Face Docker Space（由 .github/workflows/deploy-hf.yml 呼叫）。

環境變數：HF_TOKEN（必填，Write 權限）、HF_SPACE（選填，帳號/名稱）、PBD_ACCESS_PASSWORD（選填，網站密碼）
本機也可以直接執行：HF_TOKEN=... python deploy/hf_space.py
"""
from __future__ import annotations

import fnmatch
import os
import shutil
import sys
import tempfile
from pathlib import Path

from huggingface_hub import HfApi

ROOT = Path(__file__).resolve().parent.parent
FRONTMATTER = """---
title: PB Drive AI
emoji: 🏓
colorFrom: green
colorTo: gray
sdk: docker
app_port: 8000
pinned: false
short_description: 匹克球正手抽球 AI 動作分析
---

"""
SKIP_DIRS = {".git", ".github", "node_modules", "__pycache__", ".venv", "dist", "test-results", "e2e", "data", "models"}
SKIP_FILES = ["*.pt", "*.mp4", "*.mov", "*.zip", "*.db"]


def _ignore(_dir: str, names: list[str]) -> set[str]:
    return {n for n in names if n in SKIP_DIRS or any(fnmatch.fnmatch(n, p) for p in SKIP_FILES)}


def main() -> None:
    token = os.environ.get("HF_TOKEN")
    if not token:
        sys.exit("缺少 HF_TOKEN")
    api = HfApi(token=token)
    space = os.environ.get("HF_SPACE") or f"{api.whoami()['name']}/pbdrive-ai"
    api.create_repo(space, repo_type="space", space_sdk="docker", exist_ok=True, private=False)

    password = os.environ.get("PBD_ACCESS_PASSWORD", "")
    if password:
        api.add_space_secret(space, "PBD_ACCESS_PASSWORD", password)
    else:
        print("⚠️ 未設定 PBD_ACCESS_PASSWORD：網站不需密碼即可使用。")

    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp) / "space"
        shutil.copytree(ROOT, stage, ignore=_ignore)
        (stage / "README.md").write_text(FRONTMATTER + (ROOT / "README.md").read_text(encoding="utf-8"), encoding="utf-8")
        (stage / ".gitattributes").write_text("*.png filter=lfs diff=lfs merge=lfs -text\n", encoding="utf-8")
        # 單一 commit：上傳暫存目錄，並刪除 Space 上已不存在於 repo 的舊檔
        api.upload_folder(folder_path=str(stage), repo_id=space, repo_type="space",
                          delete_patterns="*", commit_message=f"Sync from GitHub {os.environ.get('GITHUB_SHA', '')[:7]}")
    print(f"✅ 已同步：https://huggingface.co/spaces/{space}")
    print(f"   網址：https://{space.replace('/', '-').replace('_', '-').lower()}.hf.space")


if __name__ == "__main__":
    main()
