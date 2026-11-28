# PB Drive AI — 單一容器（CPU 版）：FastAPI 在 :8000 同時提供 API 與前端
# 建置：docker build -t pbdrive .
# 執行：docker compose up   （或見 README）

FROM node:20-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
# libgl/glib：OpenCV；fonts-noto-cjk：標註影片中文字
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 fonts-noto-cjk \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app/backend
COPY backend/requirements.txt ./
# 先裝 CPU 版 PyTorch（比預設 CUDA 版小很多）；該來源無法連線時退回 PyPI
ARG TORCH_INDEX=https://download.pytorch.org/whl/cpu
RUN (pip install torch torchvision --index-url ${TORCH_INDEX} || pip install torch torchvision) \
    && pip install -r requirements.txt
COPY backend/ ./
COPY --from=web /web/dist /app/frontend/dist
VOLUME ["/app/backend/data", "/app/backend/models"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health')"
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
