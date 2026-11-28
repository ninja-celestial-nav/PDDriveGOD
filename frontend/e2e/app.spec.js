import { expect, test } from '@playwright/test'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const here = path.dirname(fileURLToPath(import.meta.url))
const SAMPLE = path.join(here, 'fixtures', 'sample.mp4')

async function uploadAndAnalyze(page, { quality = '快速（yolo11s）' } = {}) {
  await page.goto('/')
  await page.setInputFiles('input[type=file]', SAMPLE)
  await expect(page.getByRole('button', { name: /自動偵測擊球/ })).toBeVisible({ timeout: 30_000 })
  await page.getByRole('button', { name: quality }).first().click()
  await page.getByRole('button', { name: /自動偵測擊球/ }).click()
  await expect(page.getByTestId('shot-list').locator('li')).toHaveCount(2, { timeout: 60_000 })
  await page.getByRole('button', { name: /開始 AI 分析/ }).click()
  await expect(page.getByText('五大指標診斷')).toBeVisible({ timeout: 90_000 })
}

test('上傳 → 逐幀微調 → 自動偵測多拍 → 分析報告', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByText('拖曳正手抽球影片到這裡')).toBeVisible()
  await page.setInputFiles('input[type=file]', SAMPLE)
  await expect(page.getByTestId('frame')).toHaveText('0', { timeout: 30_000 })
  await page.getByRole('button', { name: /下一幀/ }).click()
  await expect(page.getByTestId('frame')).toHaveText('1')
  await page.keyboard.press('ArrowRight')
  await expect(page.getByTestId('frame')).toHaveText('2')

  await page.getByRole('button', { name: /自動偵測擊球/ }).click()
  await expect(page.getByTestId('shot-list').locator('li')).toHaveCount(2, { timeout: 60_000 })
  await page.getByRole('button', { name: /開始 AI 分析/ }).click()
  await expect(page.getByText('五大指標診斷')).toBeVisible({ timeout: 90_000 })

  await expect(page.getByTestId('shot-tabs')).toContainText('第 2 拍')
  await expect(page.getByText('動作時間序列')).toBeVisible()
  await expect(page.locator('article')).toHaveCount(5)
  await expect(page.getByText(/可信度/).first()).toBeVisible()
  const ok = await page.getByTestId('result-video').evaluate((v) => new Promise((res) => {
    if (v.readyState >= 2) return res(!v.error)
    v.addEventListener('loadeddata', () => res(!v.error), { once: true })
    v.addEventListener('error', () => res(false), { once: true })
  }))
  expect(ok).toBe(true)
  const [download] = await Promise.all([
    page.waitForEvent('download'),
    page.getByRole('button', { name: /匯出 PNG 報告/ }).click(),
  ])
  expect(download.suggestedFilename()).toMatch(/^PBDrive-report-\d{8}-\d{4}.*\.png$/)
  const png = await download.path()
  const head = fs.readFileSync(png).subarray(0, 8)
  expect(head.toString('hex')).toBe('89504e470d0a1a0a')
  if (process.env.PNG_OUT) await download.saveAs(process.env.PNG_OUT)

  await page.getByRole('button', { name: /第 1 拍/ }).click()
  await expect(page.getByText(/第 1 拍評分/)).toBeVisible()
})

test('歷史紀錄、設為示範、產生對照影片', async ({ page }) => {
  await uploadAndAnalyze(page)
  await uploadAndAnalyze(page)
  await page.getByRole('button', { name: /歷史與進步/ }).click()
  await expect(page.getByTestId('history-table').locator('tbody tr').nth(1)).toBeVisible()
  await expect(page.getByText('進步曲線')).toBeVisible()
  await page.locator('button[title="設為示範動作（對照基準）"]').last().click()
  await expect(page.locator('button[title="取消示範"]')).toHaveCount(1)

  await page.getByRole('button', { name: /對照示範/ }).click()
  await page.getByRole('button', { name: /產生對照影片/ }).click()
  await expect(page.getByTestId('compare-result')).toBeVisible({ timeout: 60_000 })
  await expect(page.getByText('分數差異')).toBeVisible()
})
