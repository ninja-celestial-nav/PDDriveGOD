// E2E 測試：後端以 PBD_FAKE_POSE=1（合成骨架）啟動，不需下載 YOLO 模型。
import { defineConfig } from '@playwright/test'
import os from 'node:os'
import path from 'node:path'

const PY = process.env.PYTHON || (process.platform === 'win32' ? 'python' : 'python3')
const dataDir = path.join(os.tmpdir(), `pbd-e2e-${Date.now()}`)

export default defineConfig({
  testDir: './e2e',
  timeout: 120_000,
  retries: process.env.CI ? 1 : 0,
  use: {
    baseURL: 'http://127.0.0.1:5174',
    trace: 'off',
    launchOptions: process.env.PW_CHROMIUM_PATH ? { executablePath: process.env.PW_CHROMIUM_PATH } : {},
  },
  webServer: [
    {
      command: `${PY} -m uvicorn app.main:app --host 127.0.0.1 --port 8001`,
      cwd: '../backend',
      url: 'http://127.0.0.1:8001/api/health',
      env: { PBD_FAKE_POSE: '1', PBD_DATA_DIR: dataDir },
      reuseExistingServer: false,
      timeout: 60_000,
    },
    {
      command: 'npx vite --host 127.0.0.1 --port 5174 --strictPort',
      url: 'http://127.0.0.1:5174',
      env: { VITE_API_BASE: 'http://127.0.0.1:8001' },
      reuseExistingServer: false,
      timeout: 60_000,
    },
  ],
})
