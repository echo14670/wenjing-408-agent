import { mkdirSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { pathToFileURL } from 'node:url'
import { resolve } from 'node:path'

const { chromium } = await import(process.env.PLAYWRIGHT_MODULE_PATH
  ? pathToFileURL(resolve(process.env.PLAYWRIGHT_MODULE_PATH)).href : 'playwright')
const browserKind = process.env.BETA_BROWSER || 'chrome'
const channels = new Map([['edge', 'msedge'], ['chrome', 'chrome'], ['chromium', undefined]])
if (!channels.has(browserKind)) throw new Error('BETA_BROWSER must be edge, chrome, or chromium')
const channel = channels.get(browserKind)
const base = process.env.BETA_BASE_URL || 'http://127.0.0.1:5195'
const evidenceDir = process.env.BETA_EVIDENCE_DIR
  ? resolve(process.env.BETA_EVIDENCE_DIR)
  : resolve(tmpdir(), 'wenjing-beta-acceptance')
mkdirSync(evidenceDir, { recursive: true })
const browser = await chromium.launch({ channel, headless: true })
try {
  const extractedText = '慢响应提取成功'
  const page = await browser.newPage({ viewport: { width: 1300, height: 900 } })
  await page.route('**/api/upload', async route => {
    await new Promise(resolve => setTimeout(resolve, 12_000))
    if (page.isClosed()) return
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        task_id: 'slow-upload',
        extracted_text: extractedText,
        failure_details: []
      })
    })
  })
  await page.goto(`${base}/#/?view=materials`)
  const started = Date.now()
  await page.getByLabel('选取资料文件').setInputFiles({
    name: 'slow-note.txt',
    mimeType: 'text/plain',
    buffer: Buffer.from('资料')
  })
  const alert = page.getByRole('alert')
  const preview = page.getByRole('heading', { name: '预览 slow-note.txt', exact: true })
  await preview.or(alert).first().waitFor({ timeout: 20_000 })
  const elapsedMs = Date.now() - started
  const previewVisible = await preview.isVisible()
  const alertText = await alert.isVisible() ? await alert.innerText() : null
  const previewInput = page.getByRole('textbox', { name: '提取文本预览' })
  const passed = !alertText && previewVisible && await previewInput.isEditable()
    && await previewInput.inputValue() === extractedText
  await page.screenshot({
    path: resolve(evidenceDir, 'upload-timeout.png'),
    fullPage: true
  })
  console.log(JSON.stringify({
    elapsed_ms: elapsedMs,
    alert: alertText,
    previewVisible,
    passed
  }, null, 2))
  if (!passed) process.exitCode = 1
} finally {
  await browser.close()
}
