import assert from 'node:assert/strict'
import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'

const { chromium } = await import(process.env.PLAYWRIGHT_MODULE_PATH
  ? pathToFileURL(resolve(process.env.PLAYWRIGHT_MODULE_PATH)).href : 'playwright')
const base = new URL(process.env.MATERIALS_BASE_URL || 'http://127.0.0.1:5196')
assert.ok(['127.0.0.1', 'localhost', '[::1]'].includes(base.hostname), '请使用本地工作台')
const materialsUrl = new URL('#/?view=materials', base).href
const file = { name: 'cache.txt', mimeType: 'text/plain', buffer: Buffer.from('Cache 笔记') }
const extractedText = 'Cache 数据区容量用于计算行数。'
const fixture = { task_id: 'material-test', extracted_text: extractedText, failure_details: [] }

for (const [channel, width] of [['chrome', 1280], ['msedge', 375]]) {
  const browser = await chromium.launch({ channel, headless: true })
  try {
    const page = await browser.newPage({ viewport: { width, height: 900 } })
    page.setDefaultTimeout(8000)
    let releaseUpload
    const firstUpload = new Promise(resolve => { releaseUpload = resolve })
    let calls = 0
    await page.route(url => url.pathname === '/api/upload', async route => {
      calls++
      if (calls === 1) await firstUpload
      if (calls === 2) {
        return route.fulfill({ status: 504, json: {
          detail: { code: 'parse_timeout', message: '资料提取超过 60 秒未完成，请重试' }
        } })
      }
      await route.fulfill({ json: fixture })
    })

    await page.goto(materialsUrl)
    await page.getByLabel('选取资料文件').setInputFiles(file)
    await page.getByRole('status').filter({ hasText: '正在提取资料' }).waitFor()
    await page.goto(new URL('#/quiz', base).href)
    await page.getByRole('button', { name: /返回学习工作台/ }).waitFor()
    const completed = page.waitForResponse(response => new URL(response.url()).pathname === '/api/upload')
    releaseUpload()
    await completed
    await page.goto(materialsUrl)
    const preview = page.getByRole('textbox', { name: '提取文本预览' })
    assert.equal(await preview.inputValue(), extractedText, '离开工作台期间完成的提取应能预览')
    await page.getByRole('button', { name: '确认导入', exact: true }).click()
    const saved = page.locator('.wb-material-entry')
    assert.equal(await saved.count(), 1)

    await page.getByLabel('选取资料文件').setInputFiles(file)
    await page.getByRole('alert').filter({ hasText: '资料提取超时' }).waitFor()
    assert.equal(await page.getByRole('status').filter({ hasText: '已导入' }).count(), 0)
    await page.getByRole('button', { name: '重试', exact: true }).click()
    assert.equal(await preview.inputValue(), extractedText)
    await page.getByRole('button', { name: '确认导入', exact: true }).click()
    assert.equal(await saved.count(), 1)
    assert.equal(calls, 3)
    console.log(`PASS ${channel} ${width}px · 跨页面提取预览、超时重试与保存去重`)
  } finally {
    await browser.close()
  }
}
