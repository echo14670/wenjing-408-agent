import { mkdirSync } from 'node:fs'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { resolve } from 'node:path'

const { chromium } = await import(process.env.PLAYWRIGHT_MODULE_PATH
  ? pathToFileURL(resolve(process.env.PLAYWRIGHT_MODULE_PATH)).href : 'playwright')
const browserKind = process.env.BETA_BROWSER || 'chrome'
const channel = browserKind === 'edge' ? 'msedge' : 'chrome'
const base = process.env.BETA_BASE_URL || 'http://127.0.0.1:5195'
const evidenceDir = process.env.BETA_EVIDENCE_DIR
  ? resolve(process.env.BETA_EVIDENCE_DIR)
  : fileURLToPath(new URL('../docs/beta/evidence-2026-11-29/', import.meta.url))
mkdirSync(evidenceDir, { recursive: true })
const browser = await chromium.launch({ channel, headless: true })
const page = await browser.newPage({ viewport: { width: 1300, height: 900 } })
await page.route('**/api/upload', async route => {
  await new Promise(resolve => setTimeout(resolve, 12_000))
  await route.fulfill({
    status: 200,
    contentType: 'application/json',
    body: JSON.stringify({
      task_id: 'slow-upload',
      extracted_text: '慢响应提取成功',
      failure_details: []
    })
  })
})
await page.goto(`${base}/#/?view=materials`)
await page.getByLabel('选取资料文件').setInputFiles({
  name: 'slow-note.txt',
  mimeType: 'text/plain',
  buffer: Buffer.from('资料')
})
const started = Date.now()
const alert = page.locator('[role="alert"]')
await alert.waitFor({ timeout: 20_000 })
await page.screenshot({
  path: resolve(evidenceDir, 'upload-timeout.png'),
  fullPage: true
})
console.log(JSON.stringify({
  elapsed_ms: Date.now() - started,
  alert: await alert.innerText(),
  previewVisible: await page.getByText('预览 slow-note.txt').count()
}, null, 2))
await browser.close()
