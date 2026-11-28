# PB Drive AI｜匹克球正手抽球 AI 動作分析

在本機執行的 Web App：上傳匹克球**正手抽球（Forehand Drive）**影片，Ultralytics **YOLO11 Pose** 追蹤球員骨架，自動找出影片中**每一次擊球**，用**球的飛行軌跡**精準定位擊球瞬間，計算 **5 大生物力學指標**，輸出總分、雷達圖、時間序列圖、繁體中文教練建議、**中文標註的 H.264 影片**，並保存**歷史紀錄與進步曲線**、可與**示範動作疊圖對照**、匯出 **PNG 報告**。

> 本機執行時，影片全程在你的電腦上分析，不會上傳到雲端（只有首次使用時會從 GitHub 下載模型權重）。

---

## 快速開始

### 需求
- **Python 3.10+**、**Node.js 18+**
- 約 3 GB 硬碟空間（PyTorch + 模型）。有 NVIDIA GPU 會自動使用；CPU 也可以（10 秒影片精準模式約 1 分鐘）。

### 一鍵啟動

| 系統 | 指令 |
| --- | --- |
| macOS / Linux | `./start.sh` |
| Windows | 雙擊 `start.bat` |

要給別人用公開網址：`./start.sh public` / `start.bat public`（見下方「公開網址」）。

會自動建立 `backend/.venv`、安裝依賴、同時啟動後端（:8000）與前端（:5173），並開啟 **http://127.0.0.1:5173**。
單一埠模式（build 前端後由 FastAPI 提供）：`./start.sh prod` / `start.bat prod` → http://127.0.0.1:8000。

### Docker

```bash
docker compose up --build          # http://127.0.0.1:8000
```
映像為 CPU 版 PyTorch，並內建 Noto CJK 字型（標註影片中文字）。上傳資料與模型分別掛載在 `backend/data/`、`backend/models/`。

### 公開網址（用你的電腦＋Cloudflare Tunnel，免費）

讓別人透過網址使用跑在你電腦上的網站，不需要 Cloudflare 帳號：

| 系統 | 指令 |
| --- | --- |
| macOS / Linux | `./start.sh public` |
| Windows | 在資料夾空白處開終端機，輸入 `start.bat public` |

1. 第一次會要你設定**存取密碼**（存在 `backend/data/.access_password`，之後自動沿用；刪除該檔即可更換）。
2. 自動下載 `cloudflared`（已安裝則直接使用）、建置前端、啟動後端，並印出 `https://xxxx.trycloudflare.com`。
3. 把網址和密碼給要用的人。分析在你的電腦上執行，速度和本機一樣。

注意：電腦要保持開機、視窗不要關；**每次啟動網址都會不同**（想要固定網址，可用 Cloudflare 帳號與自己的網域建立 named tunnel）；單一上傳檔案上限約 100 MB。

### 部署到 Hugging Face Spaces（需要 HF PRO）

> Hugging Face 目前只開放 PRO 訂閱者在免費 CPU 上執行 Docker Space，免費帳號建立時會回 402。因此自動部署改成**手動觸發**。

網站需要 PyTorch 與長時間背景任務，無法放在 Vercel 這類 serverless 平台；Hugging Face 的 Docker Space 可以直接跑這個容器，前後端同一個網址。

1. 到 [huggingface.co/settings/tokens](https://huggingface.co/settings/tokens) 建立 **Write** 權限的 token。
2. GitHub repo → **Settings → Secrets and variables → Actions**：
   - Secret `HF_TOKEN`：上一步的 token
   - Secret `PBD_ACCESS_PASSWORD`：網站存取密碼（不設就是公開，任何人都能用）
   - Variable `HF_SPACE`（選填）：例如 `你的帳號/pbdrive-ai`；預設 `<token 擁有者>/pbdrive-ai`
3. 在 GitHub Actions 頁手動執行 **Deploy to Hugging Face Spaces**，會自動建立／更新 Space。首次建置約 10–15 分鐘。
4. 網址：`https://<帳號>-pbdrive-ai.hf.space`，輸入密碼後即可使用。

注意：免費方案是 2 vCPU，10 秒影片精準模式約需 2–4 分鐘（可改用快速模式）；容器重啟後上傳的影片與歷史紀錄會清空；48 小時無人使用會休眠，下次開啟需等約 1 分鐘喚醒。

本機或其他主機也可以用 `PBD_ACCESS_PASSWORD=密碼` 開啟同樣的密碼保護。

### 手動啟動
```bash
cd backend && python3 -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --port 8000

cd frontend && npm install && npm run dev                         # http://127.0.0.1:5173
```

---

## 功能

### 1. 動作分析
1. **上傳**：拖曳 `.mp4` / `.mov`；設定慣用手、拍攝視角（正側面／斜側面）、**分析品質**（快速 yolo11s／精準 yolo11m）。
2. **鎖定擊球瞬間**：
   - **自動偵測擊球**：找出影片中每一次正手，並以「球被擊出瞬間的速度突變」定位擊球幀（找不到球時退回手腕速度峰值）。每拍標示來源（球軌跡／手腕速度／手動）。
   - 逐幀微調（← →、Shift 跳 5 幀、Enter 設定）、新增或移除某一拍；也可完全不設定，分析時自動偵測。
3. **分析進度**以 SSE 即時推送（模型下載 → 骨架追蹤 → 擊球定位 → 精準分析 → 評分 → 輸出影片），可隨時**取消**。
4. **分析報告**：
   - 多拍時有「總覽（平均）」與各拍分頁，並顯示**穩定度**（各拍總分標準差換算）。
   - 中文標註影片（骨架、漸層揮拍軌跡、每拍擊球點、引拍／擊球／隨揮階段、即時肘／膝角度）＋ 0.25x / 0.5x / 1x。
   - **時間序列圖**（關節角度／髖肩轉角／手腕速度），與影片同步，點圖表可跳到該幀。
   - 5 張診斷卡：量測值、理想區間、分數、修正建議、**可信度**（關鍵點直接偵測比例）、各拍分數。
   - **匯出 PNG 報告**：把白底報告版面（總分、雷達圖、五大指標與建議、各拍明細）存成一張高解析 PNG，方便傳 LINE 或社群。仍需要 PDF 時可用瀏覽器列印（Ctrl+P）另存 PDF。

### 2. 歷史與進步
每次分析自動存入本機 SQLite（`backend/data/history.db`）。顯示總分與 5 項指標的**進步曲線**、與第一次相比的變化；可查看舊報告、刪除、按 ★ 設為**示範動作**。

### 3. 對照示範
選「你的揮拍」與「示範」（可指定第幾拍），產生三欄對照影片：**你**／**骨架疊圖**（以髖部為原點、軀幹長縮放、揮拍方向統一，綠＝你、橘＝示範，已對齊擊球幀）／**示範**，並列出每項指標的分數差異。左右手不同也能比。

### 4. 暫存管理
上傳影片與快取超過 `PBD_RETENTION_DAYS`（預設 7 天）自動清除；歷史頁可查看用量並立即清除。歷史紀錄本身不會被自動刪除。

---

## 分析方法

### 兩階段骨架追蹤
- **快速**：yolo11s-pose 整段追蹤。
- **精準**：影片 ≤ 4 秒時整段用 yolo11m-pose；較長影片先用 yolo11s-pose 找出擊球，再用 yolo11m-pose **只分析每拍前後 0.9 秒**（你的 10.8 秒測試影片：從 97 秒降到約 58 秒，而且擊球區段仍是精準模型）。
- `model.track(persist=True)` + ByteTrack；主要球員＝累積「框面積 × 信心度」最高的追蹤 ID，第二階段以第一階段的框（IoU）鎖定同一人。
- 信心度 < 0.5 視為缺漏 → 線性補值（≤ 0.3 秒）→ `savgol_filter` 平滑。

### 幀率
以「總幀數 ÷ 總時長」計算真實平均幀率（正確處理手機的**可變幀率**影片），並**保留原始幀率**分析（120 / 240fps 慢動作不再降幀，上限 `PBD_MAX_FPS`=240）。所有時間窗以秒換算；轉速峰值用拋物線內插取得**次幀精度**。

### 擊球幀定位
1. 慣用手腕速度（軀幹長／秒）的峰值 → 每次擊球候選（間隔 ≥ 0.8 秒）。
2. 候選前後 0.3 秒跑 yolo11s 物件偵測（COCO sports ball / tennis racket），串出靠近手腕的球、排除地上靜止的球與誤判點，擊球幀＝球從慢速突然**連續兩步同方向高速飛出**的前一幀。

### 五大指標（門檻在 `backend/app/thresholds.json`，可校準）

| # | 指標 | 權重 | 量測方式 | 預設理想區間 |
| --- | --- | --- | --- | --- |
| 1 | 下肢蓄力 | 20% | 引拍期彎得最深那條腿的最小膝角；擊球後 0.25 秒內的蹬伸 | 膝角 120°–145°（>160° 提示站太直）；蹬伸 5°–35° |
| 2 | 髖肩分離（動力鏈） | 20% | 髖、肩轉角 φ = arccos(w/W) 的轉速峰值時間差＋最大髖肩分離角 | 髖領先肩 15–150 ms；分離 10°–45° |
| 3 | 擊球點位置 | 25% | 擊球幀**推估拍面中心**相對軀幹中心、前腳的位置（沿揮拍方向）；手腕位置保留作參考 | 拍面在前方 0.6–1.6 個軀幹長（退回手腕時 0.3–1.1） |
| 4 | 由低到高軌跡 | 20% | 擊球前後 5 幀（30fps 換算）手腕位移仰角 | 15°–35° |
| 5 | 手肘空間與隨揮 | 15% | 擊球肘角；隨揮手腕是否高於對側肩 | 110°–160°；高於對側肩 |

**推估拍面**：手腕沿前臂（肘→腕）方向再延伸一個前臂長（`paddle_reach_forearm`），假設擊球時手腕接近中立、球拍大致順著前臂。用前臂投影長度推算，會隨透視自動縮短。擊球瞬間手肘或手腕為補值、或前臂投影短於 0.25 個軀幹長（手臂朝向鏡頭）時，退回手腕並改用手腕的理想區間，診斷卡會註明。評分只用前後方向，所以拍頭下垂造成的上下誤差不影響分數。標註影片會畫出手腕→拍面連線與拍面圓圈。

每項附**可信度**：該指標用到的關鍵點中，模型直接偵測（非補值）的比例 ≥85% 高、≥60% 中、其餘低。

---

## 校準評分門檻

預設門檻是依教學原則訂的初版值。用你自己標記的影片重新計算：

```bash
cd backend && source .venv/bin/activate
python scripts/calibrate.py clips/labels.csv            # 產生 calibration_report.md 與 thresholds.calibrated.json
python scripts/calibrate.py clips/labels.csv --apply    # 套用（舊檔備份為 thresholds.json.bak）
```

`labels.csv`：
```csv
video,handedness,view,label,score,contact_frames
coach_01.mp4,right,side,good,92,
me_0301.mov,right,oblique,bad,61,68;171;279
```
- `label`（good/bad）→ 以 good 組的 15–85 百分位作為新的理想區間（good 至少 8 拍才會調整），並報告每個量測值區分好壞的能力（Cohen's d）。
- `score`（教練分數）→ 至少 5 筆時，依各指標與教練分數的相關性重新分配權重。
- 建議 10–20 段影片、好壞各半、同一拍攝角度。

---

## 測試

```bash
cd backend && pytest                       # 21 項：評分、多拍切段、球軌跡定位、高幀率、API、SSE、取消、歷史、對照、清理
cd frontend && npm run build && npx playwright install chromium && npm run test:e2e   # 瀏覽器 E2E
python backend/scripts/smoke_test.py 影片.mp4   # 用真實影片跑完整流程（需先啟動後端）
```
測試以 `PBD_FAKE_POSE=1`（合成骨架）取代 YOLO，CI 不需安裝 PyTorch。GitHub Actions 設定在 `.github/workflows/ci.yml`。

---

## 專案結構

```
PBDriveGOD/
├── start.sh / start.bat / Dockerfile / docker-compose.yml
├── .github/workflows/ci.yml          pytest + build + Playwright E2E
├── .github/workflows/deploy-hf.yml   手動同步到 Hugging Face Space（deploy/hf_space.py）
├── backend/
│   ├── app/
│   │   ├── main.py                   API 路由
│   │   ├── pose.py                   兩階段追蹤、主要球員、過濾平滑
│   │   ├── shots.py                  多拍切段、球軌跡擊球幀定位
│   │   ├── biomech.py                五大指標、可信度、時間序列、多拍彙總
│   │   ├── thresholds.json           評分門檻（可校準）
│   │   ├── video.py / fonts.py       H.264 轉檔、中文標註影片
│   │   ├── compare.py                對照影片
│   │   ├── history.py / cleanup.py   歷史紀錄（SQLite）、暫存清理
│   │   ├── jobs.py                   背景任務、SSE、取消
│   │   └── models.py                 模型下載與載入
│   ├── scripts/calibrate.py          門檻校準
│   ├── scripts/smoke_test.py         端到端測試
│   └── tests/
└── frontend/
    ├── src/components/               上傳、擊球選擇、結果、時間序列、歷史、對照、PNG 報告
    └── e2e/                          Playwright 測試
```

### 主要 API

| 方法 | 路徑 | 說明 |
| --- | --- | --- |
| POST | `/api/upload` | 上傳影片 → 轉成固定幀率 H.264 |
| POST | `/api/videos/{id}/shots` | 自動偵測所有擊球（任務） |
| POST | `/api/videos/{id}/analyze` | `{handedness, view, quality, contact_frames \| null}`（任務） |
| GET | `/api/jobs/{id}` ／ `/events` ／ POST `/cancel` | 任務狀態／SSE 串流／取消 |
| GET / PATCH / DELETE | `/api/history[/{id}]` | 歷史紀錄、設為示範、刪除 |
| POST | `/api/compare` | `{a, b, shot_a, shot_b}` 產生對照影片（任務） |
| GET / POST | `/api/storage` ／ `/api/storage/cleanup` | 暫存用量／清理 |

### 環境變數
`PBD_DEVICE`（cpu / 0 / mps）、`PBD_MODEL`、`PBD_MODEL_FAST`、`PBD_DET_MODEL`、`PBD_MAX_EDGE`（1280）、`PBD_MAX_FPS`（240）、`PBD_SEGMENT_PAD`（0.9 秒）、`PBD_TWO_STAGE_MIN_S`（4 秒）、`PBD_RETENTION_DAYS`（7）、`PBD_FONT`（自訂中文字型路徑）、`PBD_THRESHOLDS`、`PBD_ACCESS_PASSWORD`（設定後需輸入密碼才能使用）。

---

## 限制
- **2D 量測**：單鏡頭無法還原真正的 3D 轉體；髖肩轉角以 w = W·cos φ 估算，正側面最準，正面或背面拍攝誤差較大。建議固定機位比較進步。
- **3D 姿態模型（如 MotionBERT）尚未整合**：需另外安裝研究用程式碼與權重，本機 CPU 執行也很慢；目前以投影寬度換算轉角作為替代。
- 拍面位置是由前臂方向推估，手腕大幅後仰或內收時會有誤差；理想區間 0.6–1.6 是由手腕區間加上約 0.3–0.5 個軀幹長換算的初版值，尚待用標記影片校準。
- 球偵測使用 COCO 通用模型；球被遮住或畫面太小時會退回手腕速度定位（介面會標示來源）。
- 中文標註需要系統中文字型（macOS / Windows 內建；Linux 會自動下載 Noto Sans TC，離線時改用英文）。
