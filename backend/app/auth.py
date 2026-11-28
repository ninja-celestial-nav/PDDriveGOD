"""簡易密碼保護：設定 PBD_ACCESS_PASSWORD 後，所有 /api 都需要登入。

登入後取得 token（密碼的 HMAC），前端以 X-PBD-Token 標頭送出；
<video> 與 EventSource 無法自訂標頭，因此也接受 ?t= 查詢參數或 Cookie。
在 Hugging Face Spaces 的 iframe 中第三方 Cookie 可能被封鎖，所以不依賴 Cookie。
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac

from fastapi import Request
from fastapi.responses import JSONResponse

from . import config

OPEN_PATHS = {"/api/health", "/api/auth/status", "/api/auth/login"}


def enabled() -> bool:
    return bool(config.ACCESS_PASSWORD)


def make_token() -> str:
    key = hashlib.sha256(("pbd:" + config.ACCESS_PASSWORD).encode()).digest()
    return hmac.new(key, b"pbdrive-access-v1", hashlib.sha256).hexdigest()


def check_token(token: str | None) -> bool:
    return bool(token) and hmac.compare_digest(token, make_token())


def request_token(request: Request) -> str | None:
    return (request.headers.get("x-pbd-token") or request.query_params.get("t")
            or request.cookies.get("pbd_token"))


async def middleware(request: Request, call_next):
    path = request.url.path
    if (enabled() and path.startswith("/api") and path not in OPEN_PATHS
            and request.method != "OPTIONS" and not check_token(request_token(request))):
        return JSONResponse({"detail": "需要登入"}, status_code=401)
    return await call_next(request)


async def login(password: str) -> str | None:
    if not enabled():
        return ""
    if hmac.compare_digest(password.encode(), config.ACCESS_PASSWORD.encode()):
        return make_token()
    await asyncio.sleep(1.0)  # 減緩暴力猜測
    return None
