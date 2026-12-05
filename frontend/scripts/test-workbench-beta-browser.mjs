import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'

const { chromium, devices } = await import(process.env.PLAYWRIGHT_MODULE_PATH
  ? pathToFileURL(resolve(process.env.PLAYWRIGHT_MODULE_PATH)).href : 'playwright')
const base = new URL(process.env.WORKBENCH_BASE_URL || 'http://127.0.0.1:5195')
assert.ok(['127.0.0.1', 'localhost', '[::1]'].includes(base.hostname), '仅在本机运行浏览器验收')

const bank = JSON.parse(await readFile(new URL('../../backend/data/questions.json', import.meta.url), 'utf8'))
const questions = ['COP005', 'COP006', 'COP007'].map(id => bank.questions.find(q => q.question_id === id))
const question = questions[1]
const hint = '先看公式 $2^3=8$。\n\n```text\nindex = 3\n```\n\n再计算剩余位数。'
const quizId = 'bank-co-0123456789abcdef0123456789abcdef'
const quiz = {
  quiz_id: quizId, version: '1', title: '存储器层次结构',
  questions: questions.map(({ question_id, stem, options }) => ({ question_id, stem, options }))
}

const channel = process.env.WORKBENCH_BROWSER || 'chrome'
const browser = await chromium.launch({ channel, headless: true })
const context = await browser.newContext({ viewport: { width: 1300, height: 900 } })
await context.grantPermissions(['clipboard-read', 'clipboard-write'], { origin: base.origin })
const page = await context.newPage()
page.setDefaultTimeout(5000)
const errors = []
page.on('pageerror', error => errors.push(error.message))
function mockApi(route) {
  const request = route.request()
  switch (new URL(request.url()).pathname) {
    case '/api/health':
      return route.fulfill({ json: { status: 'ok', questions: 81, llm_configured: true, llm_model: 'browser-fixture' } })
    case '/api/search':
      return route.fulfill({ json: { match_type: 'original', question_data: question, similar_questions: [] } })
    case '/api/chat':
      assert.equal(request.postDataJSON().question_id, 'COP006')
      return route.fulfill({ json: { reply: hint, tool_result: '', citations: [] } })
    case '/api/quiz/generate':
      assert.equal(request.postDataJSON().subject, 'co')
      return route.fulfill({ status: 201, json: quiz })
    case `/api/quiz/${quizId}`:
      return route.fulfill({ json: quiz })
    case `/api/quiz/${quizId}/submit`: {
      const { attempt_id, answers } = request.postDataJSON()
      const results = questions.map(q => ({ question_id: q.question_id, selected: answers[q.question_id],
        correct: q.answer, is_correct: answers[q.question_id] === q.answer, solution: q.solution }))
      return route.fulfill({ json: { quiz_id: quizId, version: '1', attempt_id,
        score: results.filter(q => q.is_correct).length, total: results.length, results } })
    }
    default:
      return route.fulfill({ status: 404, json: {} })
  }
}
await page.route(url => url.pathname.startsWith('/api/'), mockApi)

const quizLink = page.getByRole('link', { name: /题库演练/ })
async function startQuiz() {
  assert.equal(await page.getByRole('link', { name: '存储器层次结构小测' }).count(), 0)
  await quizLink.click()
  assert.equal(await page.getByRole('link', { name: '开始固定小测' }).count(), 0)
  await page.getByRole('button', { name: '生成小测' }).click()
  await page.getByText('小测已生成。', { exact: true }).waitFor()
  await page.getByRole('link', { name: /开始作答/ }).first().click()
}
const quizURL = url => url.hash.startsWith(`#/quiz?quiz=${quizId}`)
const historyURL = new URL('#/?view=history', base).href

async function dragText(locator) {
  await locator.scrollIntoViewIfNeeded()
  const bounds = await locator.boundingBox()
  await page.mouse.move(bounds.x + 2, bounds.y + 8)
  await page.mouse.down()
  await page.mouse.move(bounds.x + Math.min(bounds.width - 2, 65), bounds.y + 8, { steps: 8 })
  await page.mouse.up()
  const selected = await page.evaluate(() => window.getSelection().toString())
  assert.ok(selected.trim())
  await page.keyboard.press('Control+c')
  assert.equal(await page.evaluate(() => navigator.clipboard.readText()), selected)
}

try {
  await page.goto(base.href)
  await startQuiz()
  await page.waitForURL(quizURL)
  const quizRadios = page.getByRole('radio')
  await quizRadios.first().check()
  const draftId = new URLSearchParams(new URL(page.url()).hash.split('?')[1]).get('attempt')
  assert.ok(draftId)

  await page.getByRole('button', { name: '返回学习工作台' }).click()
  await page.getByRole('button', { name: '计算机组成原理', exact: true }).click()
  await startQuiz()
  await page.waitForURL(quizURL)
  for (const [i, letter] of ['A', 'B', 'B'].entries()) {
    if (i) await page.getByRole('button', { name: '下一题', exact: true }).click()
    await quizRadios.nth(letter.charCodeAt(0) - 65).check()
  }
  const resultId = new URLSearchParams(new URL(page.url()).hash.split('?')[1]).get('attempt')
  assert.ok(resultId && resultId !== draftId)
  await page.getByRole('button', { name: '交卷', exact: true }).click()
  await page.getByRole('button', { name: '重做' }).waitFor()

  await page.goto(historyURL)
  await page.getByRole('link', { name: /未交卷/ }).click()
  await page.waitForURL(url => url.hash.includes(`attempt=${draftId}`))
  await page.getByRole('button', { name: '第 1 题，已作答', exact: true }).click()
  await quizRadios.first().waitFor()
  assert.equal(await quizRadios.first().isChecked(), true)
  await page.goto(historyURL)
  await page.getByRole('link', { name: /已交卷.*2\/3/ }).click()
  await page.waitForURL(url => url.hash.includes(`attempt=${resultId}`))
  await page.getByRole('button', { name: '重做' }).waitFor()
  console.log('通过：首页与计组题库组卷、原草稿与成绩恢复')

  await page.goto(new URL('#/?q=COP006', base).href)
  await page.getByRole('button', { name: '搜索题库' }).click()
  const stem = page.locator('.wb-stem')
  const options = page.locator('.wb-options')
  await dragText(stem)
  const text = options.getByText(question.options[0], { exact: true })
  await dragText(text)
  assert.equal(await options.locator(':checked').count(), 0)
  assert.equal(await page.locator('.wb-solution').count(), 0)
  await text.click()
  assert.equal(await options.getByRole('radio').first().isChecked(), true)
  await dragText(options.getByText(question.options[1], { exact: true }))
  assert.equal(await options.getByRole('radio').first().isChecked(), true)
  console.log('通过：COP006 桌面拖选题干与选项、作答状态与答案可见性')

  await page.getByPlaceholder('写下你的思路，或追问题目的某一步…').fill('先给一个提示')
  await page.getByRole('button', { name: '发送追问', exact: true }).click()
  const assistant = page.locator('.wb-assistant').filter({ hasText: '再计算剩余位数。' })
  const download = page.waitForEvent('download')
  await assistant.getByRole('button', { name: '下载 .md' }).click()
  const file = await download
  assert.match(file.suggestedFilename(), /\.md$/)
  assert.equal(await readFile(await file.path(), 'utf8'), hint)
  await assistant.getByRole('button', { name: '复制原文' }).click()
  await assistant.getByRole('status').filter({ hasText: '已复制' }).waitFor()
  const copied = await page.evaluate(() => navigator.clipboard.readText())
  assert.equal(copied.replaceAll('\r\n', '\n'), hint)
  assert.equal(await page.locator('.wb-solution').count(), 0)

  await page.getByRole('button', { name: '复制题目链接' }).click()
  await page.getByText('链接已复制', { exact: true }).waitFor()
  assert.equal(await page.evaluate(() => navigator.clipboard.readText()), new URL('#/?practice=COP006', base).href)

  await page.evaluate(() => {
    Object.defineProperty(navigator, 'clipboard', { value: undefined })
    document.execCommand = () => false
  })
  await assistant.getByRole('button', { name: '复制原文' }).click()
  const manualInput = assistant.getByRole('textbox', { name: '讲解 Markdown 原文' })
  assert.equal(await manualInput.inputValue(), hint)
  assert.equal(await manualInput.evaluate(input => input.selectionEnd - input.selectionStart), hint.length)
  await page.getByRole('button', { name: '复制题目链接' }).click()
  assert.equal(await page.getByRole('textbox', { name: '题目分享链接' }).inputValue(), new URL('#/?practice=COP006', base).href)

  await page.getByRole('button', { name: '查看参考答案' }).click()
  const solution = page.locator('.wb-solution')
  const solutionDownload = page.waitForEvent('download')
  await solution.getByRole('button', { name: '下载 .md' }).click()
  assert.equal(await readFile(await (await solutionDownload).path(), 'utf8'), question.solution)
  assert.deepEqual(errors, [])
  console.log(`通过（${channel}）：讲解下载、剪贴板复制与手动复制，保留公式、代码围栏和换行`)

  const mobile = await browser.newContext(devices['Pixel 7'])
  const touchPage = await mobile.newPage()
  await touchPage.route(url => url.pathname.startsWith('/api/'), mockApi)
  await touchPage.goto(new URL('#/?q=COP006', base).href)
  await touchPage.getByRole('button', { name: '搜索题库' }).tap()
  const touchOption = touchPage.locator('.wb-option-text').first()
  await touchOption.scrollIntoViewIfNeeded()
  assert.equal(await touchOption.evaluate(element => getComputedStyle(element).userSelect), 'text')
  assert.equal(await touchPage.locator('.wb-stem').evaluate(element => getComputedStyle(element).userSelect), 'text')
  const bounds = await touchOption.boundingBox()
  const cdp = await mobile.newCDPSession(touchPage)
  await cdp.send('Input.dispatchTouchEvent', { type: 'touchStart',
    touchPoints: [{ x: bounds.x + 12, y: bounds.y + 8 }] })
  await new Promise(resolve => setTimeout(resolve, 650)) // 让触点超过长按阈值。
  await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] })
  const touchRadio = touchPage.locator('.wb-options input').first()
  assert.equal(await touchRadio.isChecked(), false)
  await touchOption.tap()
  assert.equal(await touchRadio.isChecked(), true)
  await mobile.close()
  console.log(`通过（${channel}）：触屏模拟中，长按选项文字不作答，轻点仍可作答`)
} finally {
  await browser.close()
}
