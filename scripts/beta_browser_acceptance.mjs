import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { mkdirSync } from 'node:fs'
import { tmpdir } from 'node:os'
import path from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { resolve } from 'node:path'

const { chromium } = await import(process.env.PLAYWRIGHT_MODULE_PATH
  ? pathToFileURL(resolve(process.env.PLAYWRIGHT_MODULE_PATH)).href : 'playwright')

const browserKind = process.env.BETA_BROWSER || 'edge'
const base = process.env.BETA_BASE_URL || 'http://127.0.0.1:5195'
const evidenceDir = process.env.BETA_EVIDENCE_DIR
  ? resolve(process.env.BETA_EVIDENCE_DIR)
  : path.join(tmpdir(), 'wenjing-beta-acceptance')
mkdirSync(evidenceDir, { recursive: true })
const channels = new Map([['edge', 'msedge'], ['chrome', 'chrome'], ['chromium', undefined]])
if (!channels.has(browserKind)) throw new Error('BETA_BROWSER must be edge, chrome, or chromium')
const channel = channels.get(browserKind)
const bank = JSON.parse(await readFile(
  fileURLToPath(new URL('../backend/data/questions.json', import.meta.url)),
  'utf8'
))
const stem = bank.questions.find(question => question.question_id === 'COP006').stem
const searchHash = `#/?q=${encodeURIComponent(stem)}`
const browser = await chromium.launch({ channel, headless: true })
const checks = []
const errors = []

try {
  const direct = await browser.newContext({ viewport: { width: 1300, height: 900 } })
  const page = await direct.newPage()
  page.on('pageerror', error => errors.push(error.message))
  await page.goto(`${base}/${searchHash}`)
  await page.getByRole('button', { name: '搜索题库' }).click()
  await page.getByText(stem, { exact: true }).waitFor()
  await page.getByRole('button', { name: '直接讲解', exact: true }).click()
  const reveal = page.getByRole('button', { name: '查看参考答案' })
  if (await reveal.count()) await reveal.click()
  await page.getByPlaceholder('写下你的思路，或追问题目的某一步…').fill('请结合这道题继续讲解')
  await page.getByRole('button', { name: '发送追问', exact: true }).click()
  await page.getByText('模拟流式答复：', { exact: false }).waitFor({ timeout: 10_000 })
  await page.getByRole('button', { name: '停止生成' }).click()
  await page.getByText('已停止生成，可以继续提问。', { exact: true }).waitFor()
  await page.waitForTimeout(1_600)
  assert.equal(await page.getByText('模拟流式答复：', { exact: false }).isVisible(), true)
  assert.equal((await page.getByText('后续停止后不应出现。', { exact: false }).count()), 0)
  assert.equal(await page.getByPlaceholder('写下你的思路，或追问题目的某一步…').isEnabled(), true)
  await page.screenshot({
    path: path.join(evidenceDir, `${browserKind}-direct-stopped.png`),
    fullPage: true
  })
  checks.push('直接讲解中途停止：保留已生成文字，迟到内容未写入，输入栏恢复')
  await direct.close()

  const guided = await browser.newContext({
    viewport: { width: 375, height: 812 },
    hasTouch: true,
    isMobile: true
  })
  const mobile = await guided.newPage()
  mobile.on('pageerror', error => errors.push(error.message))
  await mobile.goto(`${base}/${searchHash}`)
  await mobile.getByRole('button', { name: '搜索题库' }).tap()
  await mobile.getByText(stem, { exact: true }).waitFor()
  await mobile.getByPlaceholder('写下你的思路，或追问题目的某一步…').fill('先提示我第一步')
  await mobile.getByRole('button', { name: '发送追问', exact: true }).tap()
  await mobile.getByRole('button', { name: '停止生成' }).waitFor()
  await mobile.getByRole('button', { name: '停止生成' }).tap()
  await mobile.getByText('已停止生成，可以继续提问。', { exact: true }).waitFor()
  const overflow = await mobile.evaluate(() =>
    document.documentElement.scrollWidth - document.documentElement.clientWidth)
  assert.equal(overflow, 0)
  await mobile.screenshot({
    path: path.join(evidenceDir, `${browserKind}-guided-stopped-mobile.png`),
    fullPage: true
  })
  checks.push('引导等待中停止：375 px 可停止且无横向滚动')
  await guided.close()

  const quiz = await browser.newContext({ viewport: { width: 1300, height: 900 } })
  const quizPage = await quiz.newPage()
  quizPage.on('pageerror', error => errors.push(error.message))
  await quizPage.goto(`${base}/#/`)
  await quizPage.getByRole('link', { name: '存储器层次结构小测' }).click()
  await quizPage.waitForURL(url => url.hash.startsWith('#/quiz'))
  const radios = quizPage.getByRole('radio')
  for (const [index, letter] of ['A', 'B', 'B'].entries()) {
    if (index) await quizPage.getByRole('button', { name: '下一题', exact: true }).click()
    await radios.nth(letter.charCodeAt(0) - 65).check()
  }
  await quizPage.getByRole('button', { name: '交卷', exact: true }).click()
  const score = quizPage.getByRole('status').filter({ hasText: '本次得分' })
  await score.waitFor()
  assert.match(await score.innerText(), /2\s*\/\s*3/)
  const attemptUrl = quizPage.url()
  await quizPage.reload()
  await quizPage.getByRole('status').filter({ hasText: '本次得分' }).waitFor()
  assert.match(await quizPage.getByRole('status').filter({ hasText: '本次得分' }).innerText(), /2\s*\/\s*3/)
  assert.equal(quizPage.url(), attemptUrl)
  await quizPage.screenshot({
    path: path.join(evidenceDir, `${browserKind}-quiz-score.png`),
    fullPage: true
  })
  checks.push('真实后端三题小测：A/B/B 得 2/3，刷新恢复同一成绩')
  await quiz.close()
} finally {
  await browser.close()
}

assert.deepEqual(errors, [])
console.log(JSON.stringify({ browser: browserKind, passed: true, checks }, null, 2))
