import assert from 'node:assert/strict'
import { pathToFileURL } from 'node:url'
import { resolve } from 'node:path'

const { chromium } = await import(process.env.PLAYWRIGHT_MODULE_PATH
  ? pathToFileURL(resolve(process.env.PLAYWRIGHT_MODULE_PATH)).href : 'playwright')
const base = process.env.SIMILAR_BASE_URL || 'http://127.0.0.1:5198'
assert.ok(['127.0.0.1', 'localhost', '[::1]'].includes(new URL(base).hostname), '相似题回归只允许连接本机')
const query = '请解释二叉树的父子结点关系'
const candidate = { question_id: 'AUDIT-1', subject: '数据结构', stem: '相似候选题干摘要', source_ref: '本机回归样例' }
const complete = { ...candidate, stem: '二叉树中的根结点有几个父结点？', options: ['A. 零个', 'B. 一个'],
  answer: 'A', solution: '根没有父结点。', review_state: 'verified' }
for (const channel of ['chrome', 'msedge']) {
  const browser = await chromium.launch({ channel, headless: true })
  try {
    const page = await browser.newPage()
    page.setDefaultTimeout(7000)
    let detailStatus = 404
    let detail = { detail: '模拟题目暂不可用' }
    const requests = []
    let detailRequests = 0
    await page.route('**/api/**', route => {
      const path = new URL(route.request().url()).pathname
      if (path === '/api/search') return route.fulfill({ json: { match_type: 'similar', question_data: null, similar_questions: [candidate] } })
      if (path === '/api/question/AUDIT-1') {
        detailRequests++
        return route.fulfill({ status: detailStatus, json: detail })
      }
      if (path === '/api/chat') {
        requests.push(route.request().postDataJSON().question_id)
        return route.fulfill({ json: { reply: '提示：先回想图的根结点定义。', citations: [], tool_result: '' } })
      }
      return route.continue()
    })
    await page.goto(base)
    await page.getByRole('button', { name: '搜题', exact: true }).click()
    await page.getByRole('textbox', { name: '学习输入' }).fill(query)
    await page.getByRole('button', { name: '搜索题库' }).click()
    const open = page.getByRole('button', { name: /相似候选题干摘要/ })
    await open.waitFor()
    const beforeUrl = page.url()
    const beforeCalls = requests.length
    for (const status of [404, 500, 200]) {
      detailStatus = status
      if (status === 200) detail = { question_id: candidate.question_id, stem: complete.stem }
      const failed = page.waitForResponse(response => response.url().endsWith('/api/question/AUDIT-1'))
      await open.click()
      await failed
      await page.getByRole('alert').filter({ hasText: /相似题详情加载失败/ }).waitFor()
      assert.equal(page.url(), beforeUrl)
      assert.equal(requests.length, beforeCalls)
      assert.equal(await page.getByRole('textbox', { name: '学习输入' }).isEnabled(), true)
    }
    detail = complete
    await open.click()
    await page.locator('.wb-stem').getByText(complete.stem).waitFor()
    assert.notEqual(page.url(), beforeUrl)
    await page.locator('.wb-options').getByText('B. 一个', { exact: true }).waitFor()
    assert.equal(detailRequests, 4)
    console.log('PASS ' + channel + ' current similar topic flow: 404 / 500 / incomplete response preserve original, valid response opens separate question')
  } finally {
    await browser.close()
  }
}
