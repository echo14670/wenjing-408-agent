import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'

const { chromium } = await import(process.env.PLAYWRIGHT_MODULE_PATH
  ? pathToFileURL(resolve(process.env.PLAYWRIGHT_MODULE_PATH)).href : 'playwright')
const base = new URL(process.env.HISTORY_BASE_URL || 'http://127.0.0.1:5189')
if (!['127.0.0.1', 'localhost', '[::1]'].includes(base.hostname)) {
  throw new Error('请在本地启动工作台与真实后端再跑验收')
}
const quizKeyPrefix = 'wj:v1:quiz:attempt:'
const savedReply = '这是 Alpha 备份中已经保存的讲解。'
const stem = 'Alpha 历史兼容测试题'
const alphaBackup = {
  format: 'wenjing-history',
  version: 1,
  sessions: [{
    session_id: 'alpha-restore',
    question_id: 'COP006',
    question_stem: stem,
    title: stem,
    mode: 'guided',
    match_type: 'original',
    answer_revealed: false,
    messages: [{ role: 'assistant', content: savedReply, kind: 'hint' }],
    result_snapshot: {
      matchType: 'original', workspaceIntent: 'search', workspaceSubject: '计算机组成原理',
      question: { questionId: 'COP006', subject: '计算机组成原理', stem, options: ['A. 甲', 'B. 乙'] }
    },
    created_at: '2026-11-19T08:00:00+08:00'
  }]
}

function archivedAnswer(id, title, day, workspaceSubject, subject) {
  const example = alphaBackup.sessions[0]
  return {
    ...example,
    session_id: id,
    question_stem: title,
    title,
    updated_at: new Date(Date.UTC(2026, 9, day)).toISOString(),
    result_snapshot: { ...example.result_snapshot, workspaceSubject,
      question: { ...example.result_snapshot.question, stem: title, subject } }
  }
}

async function checkTwoTabs(browser) {
  const context = await browser.newContext()
  try {
    const left = await context.newPage()
    const right = await context.newPage()
    const home = new URL('/#/', base).href
    for (const page of [left, right]) {
      page.setDefaultTimeout(12000)
      await page.goto(home)
      await page.getByRole('region', { name: '题单入口' }).waitFor()
    }
    const quiz = new URL('/#/quiz', base).href
    const answer = (page, letter) => page.locator('.quiz-question input[value="' + letter + '"]')
    await left.goto(quiz)
    await answer(left, 'A').check()
    await right.goto(quiz)
    await answer(right, 'B').check()
    await left.reload()
    await left.getByRole('button', { name: '第 1 题，已作答', exact: true }).click()
    assert.equal(await answer(left, 'A').isChecked(), true)
    await right.reload()
    await right.getByRole('button', { name: '第 1 题，已作答', exact: true }).click()
    assert.equal(await answer(right, 'B').isChecked(), true)

    const historyUrl = new URL('/#/history', base).href
    const deleted = '双标签删除验收'
    await left.goto(historyUrl)
    await left.getByLabel('选取答疑记录备份').setInputFiles({
      name: 'two-tabs.json',
      mimeType: 'application/json',
      buffer: Buffer.from(JSON.stringify({
        ...alphaBackup, sessions: [archivedAnswer('two-tabs-delete', deleted, 1)]
      })),
    })
    await left.getByRole('button', { name: '确认导入备份' }).click()
    await left.getByText(deleted, { exact: true }).waitFor()
    await right.goto(historyUrl)
    await right.reload()
    await right.getByText(deleted, { exact: true }).waitFor()
    await left.getByRole('button', { name: '选择', exact: true }).click()
    await left.getByRole('checkbox', { name: '选择 ' + deleted }).check()
    left.once('dialog', dialog => dialog.accept())
    await left.getByRole('button', { name: '删除所选' }).click()
    await left.getByText(deleted, { exact: true }).waitFor({ state: 'hidden' })

    await right.getByRole('button', { name: '新提问', exact: true }).click()
    await right.getByRole('button', { name: '搜题', exact: true }).click()
    await right.getByPlaceholder('输入题干、题库题号或考点关键词…').fill('COP006')
    await right.getByRole('button', { name: '搜索题库', exact: true }).click()
    await right.getByText('COP006', { exact: true }).first().waitFor()
    await left.reload()
    const records = left.getByRole('list', { name: '本机学习记录' })
    await records.getByRole('button', { name: /答疑/ }).waitFor()
    assert.equal(await records.getByText(deleted, { exact: true }).count(), 0)
  } finally {
    await context.close()
  }
}

async function checkOrdinaryVariant(page, base) {
  await page.goto(new URL('/#/?view=quizzes&subject=co', base).href)
  const generated = page.waitForResponse(response => response.url().endsWith('/api/quiz/generate') && response.ok())
  await page.getByRole('button', { name: '生成小测' }).click()
  const sheet = await (await generated).json()
  const seed = sheet.questions.find(question => question.variant_kind === 'computed')
  assert.ok(seed, '普通计组卷应至少有一道可复算的同考点题')
  await page.getByRole('link', { name: /开始作答/ }).first().click()
  const sourceQuestion = page.getByRole('button', { name: new RegExp(`^第 ${sheet.questions.indexOf(seed) + 1} 题`) })
  await sourceQuestion.click()
  await page.locator('.quiz-question input[value="B"]').check()
  const parentId = new URLSearchParams(new URL(page.url()).hash.split('?')[1]).get('attempt')
  const created = page.waitForResponse(response => response.url().endsWith('/variant') && response.ok())
  await page.getByRole('button', { name: '练一道同考点变式' }).click()
  const paper = await (await created).json()
  await page.waitForURL(url => url.hash.includes(paper.quiz_id) && url.hash.includes('attempt='))
  const answer = await page.request.get(new URL(
    `/api/quiz/${paper.quiz_id}/questions/${paper.questions[0].question_id}/solution?version=${paper.version}`, base,
  ).href)
  assert.equal(answer.ok(), true)
  const { answer: correct } = await answer.json()
  await page.locator(`.quiz-question input[value="${correct}"]`).check()
  await page.getByRole('button', { name: '交卷', exact: true }).click()
  await page.locator('.quiz-score').getByText('1 / 1').waitFor()
  await checkQuizReview(page, paper)
  await page.goto(new URL('/#/history', base).href)
  const variantRecord = page.getByRole('list', { name: '本机学习记录' })
    .getByRole('link', { name: /同考点变式.*已交卷/ })
  await variantRecord.click()
  await page.locator('.quiz-score').getByText('1 / 1').waitFor()
  await page.getByText('复盘第二轮受控回答', { exact: true }).waitFor()
  await page.reload()
  await page.locator('.quiz-score').getByText('1 / 1').waitFor()
  await page.getByRole('link', { name: '返回原题和作答' }).click()
  await page.waitForURL(url => url.hash.includes(parentId))
  await page.locator('.quiz-question input[value="B"]:checked').waitFor()
}

async function checkQuizReview(page, paper) {
  const requests = []
  const questionId = paper.questions[0].question_id
  const reply = async route => {
    requests.push(route.request().postDataJSON())
    if (requests.length === 1) {
      await route.fulfill({ status: 502, json: { detail: { message: '复盘测试临时失败' } } })
      return
    }
    await route.fulfill({ json: { reply: requests.length === 2 ? '复盘第一轮受控回答' : '复盘第二轮受控回答' } })
  }
  await page.route('**/api/chat', reply)
  try {
    await page.getByRole('button', { name: '问 AI', exact: true }).click()
    const field = page.getByPlaceholder('问问这道题，或复盘本次小测…')
    const send = page.getByRole('button', { name: '发送追问' })
    await field.fill('为什么这里要除以组数？')
    await send.click()
    await page.getByRole('alert').getByRole('button', { name: '重试' }).click()
    await page.getByText('复盘第一轮受控回答', { exact: true }).waitFor()
    assert.equal(requests.length, 2)
    assert.deepEqual(requests[0].session_messages, requests[1].session_messages)
    assert.match(requests[0].session_messages.at(-1).content, /为什么这里要除以组数/)
    assert.equal(requests[0].quiz_review.question_id, questionId)
    assert.equal(requests[0].quiz_review.quiz_id, paper.quiz_id)
    assert.equal(requests[0].quiz_review.attempt_id,
      new URLSearchParams(new URL(page.url()).hash.split('?')[1]).get('attempt'))
    await field.fill('我怎么检查最后一步？')
    await send.click()
    await page.getByText('复盘第二轮受控回答', { exact: true }).waitFor()
    assert.equal(requests.length, 3)
    assert.match(requests[2].session_messages.at(-1).content, /我怎么检查最后一步/)
    assert.equal(await page.getByText('为什么这里要除以组数？', { exact: true }).count(), 1)
  } finally {
    await page.unroute('**/api/chat', reply)
  }
}

async function checkSharedAnswer(browser) {
  const context = await browser.newContext({ acceptDownloads: true })
  try {
    const a = await context.newPage()
    const b = await context.newPage()
    a.setDefaultTimeout(12000)
    b.setDefaultTimeout(12000)
    const historyUrl = new URL('/#/history', base).href
    const caseTitle = '跨标签答疑验收'
    const keptTitle = '备份应保留的答疑'
    const first = '甲的追问'
    const second = '乙的追问'
    const responseA = '甲标签页的回复'
    const responseB = '乙标签页的回复'
    const input = page => page.getByPlaceholder('写下你的思路，或追问题目的某一步…')
    const requests = []
    await context.route('**/api/chat', async route => {
      const data = route.request().postDataJSON()
      requests.push(data.session_messages)
      const reply = data.session_messages.at(-1).content === second ? responseB : responseA
      await route.fulfill({ json: { reply, tool_result: '', citations: [] } })
    })
    await a.goto(historyUrl)
    await a.getByLabel('选取答疑记录备份').setInputFiles({
      name: 'shared.json',
      mimeType: 'application/json',
      buffer: Buffer.from(JSON.stringify({
        ...alphaBackup, sessions: [
          archivedAnswer('shared-conversation', caseTitle, 1, '计算机组成原理', '计算机组成原理'),
          archivedAnswer('backup-kept', keptTitle, 2),
        ],
      })),
    })
    await a.getByRole('button', { name: '确认导入备份' }).click()
    await a.getByRole('list', { name: '本机学习记录' }).getByText(caseTitle, { exact: true }).waitFor()
    const sameChat = new URL('/#/?sid=shared-conversation', base).href
    for (const page of [a, b]) {
      await page.goto(sameChat)
      await input(page).waitFor()
    }
    await input(a).fill(first)
    await a.getByRole('button', { name: '发送追问' }).click()
    await a.getByText(responseA, { exact: true }).waitFor()
    await input(b).fill(second)
    await b.getByRole('button', { name: '发送追问' }).click()
    await b.getByText(responseB, { exact: true }).waitFor()
    assert.equal(requests.length, 2)
    const contextForB = requests[1].map(message => message.content).join('\n')
    assert.match(contextForB, /甲的追问/)
    assert.match(contextForB, /甲标签页的回复/)
    await a.reload()
    for (const content of [first, responseA, second, responseB]) {
      await a.getByText(content, { exact: true }).waitFor()
    }

    await b.goto(historyUrl)
    await b.getByRole('list', { name: '本机学习记录' }).getByText(caseTitle, { exact: true }).waitFor()
    await a.goto(historyUrl)
    a.once('dialog', dialog => dialog.accept())
    await a.getByRole('button', { name: '删除记录 ' + caseTitle }).click()
    await b.getByRole('list', { name: '本机学习记录' }).getByText(caseTitle, { exact: true }).waitFor({ state: 'hidden' })
    const download = b.waitForEvent('download')
    await b.getByRole('button', { name: '导出备份' }).click()
    const exported = JSON.parse(await readFile(await (await download).path(), 'utf8'))
    assert.deepEqual(exported.sessions.map(session => session.session_id), ['backup-kept'])
  } finally {
    await context.close()
  }
}

for (const [channel, width] of [['chrome', 1440], ['msedge', 375]]) {
  const browser = await chromium.launch({ channel, headless: true })
  try {
    const context = await browser.newContext({ viewport: { width, height: 950 }, acceptDownloads: true })
    const page = await context.newPage()
    page.setDefaultTimeout(12000)
    const errors = []
    let sentChat = 0
    let submissions = 0
    page.on('pageerror', error => errors.push(error.message))
    page.on('request', request => {
      const { pathname } = new URL(request.url())
      if (pathname === '/api/chat') sentChat++
      if (pathname === '/api/quiz/co-memory-01/submit') submissions++
    })
    const visit = hash => page.goto(new URL(hash, base).href)
    const attemptId = () => new URLSearchParams(new URL(page.url()).hash.split('?')[1]).get('attempt')
    const recordList = page.getByRole('list', { name: '本机学习记录' })
    const showFirst = () => page.getByRole('button', { name: '第 1 题，已作答', exact: true }).click()
    const nextQuestion = () => page.getByRole('button', { name: '下一题', exact: true }).click()
    const answer = letter => page.locator('.quiz-question').locator(`input[value="${letter}"]`)

    await visit('/#/history')
    await page.getByText('暂无学习记录，可以从搜题或小测开始。').waitFor()
    await page.getByLabel('选取答疑记录备份').setInputFiles({
      name: 'alpha-history.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(alphaBackup))
    })
    await page.getByRole('button', { name: '确认导入备份' }).click()
    await recordList.getByRole('button', { name: /Alpha 历史兼容测试题.*答疑/ }).click()
    await page.getByText(savedReply, { exact:true }).waitFor()
    await page.reload()
    await page.getByText(savedReply, { exact:true }).waitFor()
    assert.equal(sentChat, 0, '历史恢复不重新调用模型')

    await visit('/#/quiz')
    await page.waitForURL(url => url.hash.includes('attempt='))
    const originalId = attemptId()
    await answer('A').check()
    await page.reload()
    await showFirst()
    await answer('A').waitFor()
    assert.equal(await answer('A').isChecked(), true)
    assert.equal(attemptId(), originalId)
    await visit('/#/history')
    await recordList.getByRole('link', { name: /小测 · 未交卷 · 已答 1\/3 题/ }).click()
    await showFirst()
    await answer('A').waitFor()
    assert.equal(attemptId(), originalId)
    assert.equal(await answer('A').isChecked(), true)

    await nextQuestion()
    await answer('B').check()
    await nextQuestion()
    await answer('B').check()
    const posted = page.waitForResponse(response =>
      response.url().endsWith('/api/quiz/co-memory-01/submit') && response.request().method() === 'POST')
    await page.getByRole('button', { name: '交卷', exact: true }).click()
    const response = await posted
    assert.equal(response.ok(), true)
    const result = await response.json()
    assert.equal(result.attempt_id, originalId)
    assert.equal(result.version, '1')
    assert.deepEqual([result.score, result.total], [2, 3])
    assert.deepEqual(result.results.filter(item => item.is_correct).map(item => item.question_id), ['COP005', 'COP007'])
    await page.locator('.quiz-score').getByText('2 / 3').waitFor()
    await page.getByRole('button', { name: '重做一套' }).click()
    await page.waitForURL(url => url.hash.includes('attempt=') && !url.hash.includes(originalId))
    const redoId = attemptId()
    await answer('D').check()
    await visit('/#/history')
    const completed = recordList.getByRole('link', { name: /小测 · 已交卷 · 2\/3 分 · 版本 1/ })
    const draft = recordList.getByRole('link', { name: /小测 · 未交卷 · 已答 1\/3 题/ })
    assert.match(await completed.getAttribute('href'), new RegExp(originalId))
    assert.match(await draft.getAttribute('href'), new RegExp(redoId))
    assert.equal(await recordList.locator('li').count(), 3)
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), true)
    await completed.click()
    await page.locator('.quiz-score').getByText('2 / 3').waitFor()
    await page.reload()
    await page.locator('.quiz-score').getByText('2 / 3').waitFor()
    assert.equal(attemptId(), originalId)
    assert.equal(submissions, 1, '查看旧成绩不重复交卷')

    await visit('/#/quiz?quiz=co-memory-01&attempt=missing-draft')
    await page.getByRole('alert').filter({ hasText: /作答记录在当前浏览器中不可用/ }).waitFor()
    await page.evaluate(key => {
      const attempt = JSON.parse(localStorage.getItem(key))
      attempt.result = null
      localStorage.setItem(key, JSON.stringify(attempt))
    }, quizKeyPrefix + originalId)
    await visit(`/#/quiz?quiz=co-memory-01&attempt=${originalId}`)
    await page.reload()
    await page.getByRole('alert').filter({ hasText: /成绩记录在当前浏览器中不可用/ }).waitFor()
    assert.equal(await page.evaluate(prefix => Object.keys(localStorage).filter(key => key.startsWith(prefix)).length, quizKeyPrefix), 2)
    assert.equal(submissions, 1)

    const archiveBackup = { ...alphaBackup, sessions: [
      ...Array.from({ length: 16 }, (_, i) =>
        archivedAnswer('ds-' + (i + 1), '归档数据结构 ' + (i + 1), i + 1, '数据结构', '计算机组成原理')),
      archivedAnswer('os-1', '归档操作系统 1', 1, undefined, '操作系统'),
      archivedAnswer('os-2', '归档操作系统 2', 2, undefined, '操作系统'),
      archivedAnswer('unknown', '归档未归类', 1)
    ] }
    await visit('/#/history')
    await page.getByLabel('选取答疑记录备份').setInputFiles({
      name: 'archive-history.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(archiveBackup))
    })
    await page.getByRole('button', { name: '确认导入备份' }).click()
    await page.getByText('已导入 19 条答疑记录。', { exact: true }).waitFor()
    if (width === 375) await page.getByRole('button', { name: '显示或收起导航' }).click()
    await page.getByRole('button', { name: '数据结构学习记录' }).click()
    const dsArchive = page.locator('#archive-ds')
    assert.equal(await dsArchive.getByRole('listitem').count(), 5)
    await dsArchive.getByRole('button', { name: '展开至 15 条' }).click()
    assert.equal(await dsArchive.getByRole('listitem').count(), 15)
    await dsArchive.getByRole('button', { name: '收起到 5 条' }).click()
    assert.equal(await dsArchive.getByRole('listitem').count(), 5)
    await dsArchive.getByRole('button', { name: '查看全部' }).click()
    await page.waitForURL(url => url.hash.includes('view=history&subject=ds'))
    assert.equal(await recordList.getByRole('listitem').count(), 16)
    const filter = page.getByLabel('学科', { exact: true })
    await filter.selectOption('os')
    await page.waitForURL(url => url.hash.includes('subject=os'))
    assert.equal(await recordList.getByRole('listitem').count(), 2)
    await filter.selectOption('unclassified')
    await page.waitForURL(url => url.hash.includes('subject=unclassified'))
    assert.equal(await recordList.getByRole('listitem').count(), 1)
    await recordList.getByRole('button', { name: /^归档未归类.*答疑/ }).click()
    await page.waitForURL(url => url.hash.includes('sid=unknown'))
    await page.getByText(savedReply, { exact: true }).waitFor()
    await visit('/#/?view=history&subject=co')
    await recordList.getByRole('link', { name: /未交卷/ }).waitFor()
    assert.equal(await recordList.getByRole('listitem').count(), 3)
    await recordList.getByRole('link', { name: /未交卷/ }).click()
    assert.equal(attemptId(), redoId)
    await showFirst()
    await answer('D').waitFor()
    assert.equal(await answer('D').isChecked(), true)
    assert.equal(sentChat, 0)

    await visit('/#/?view=history&subject=co')
    await recordList.getByRole('link', { name: /未交卷/ }).waitFor()
    const observer = await page.context().newPage()
    await observer.goto(new URL('/#/history', base).href)
    await page.getByRole('button', { name: '选择', exact: true }).click()
    const remove = page.getByRole('button', { name: '删除所选', exact: true })
    assert.equal(await remove.isDisabled(), true)
    await page.getByRole('checkbox', { name: '全选当前列表' }).check()
    await page.getByRole('status').getByText('已选 3 条').waitFor()
    await page.getByLabel('学科', { exact: true }).selectOption('os')
    await page.getByRole('status').getByText('已选 0 条').waitFor()
    assert.equal(await remove.isDisabled(), true)
    await page.getByLabel('学科', { exact: true }).selectOption('co')
    await recordList.getByRole('checkbox', { name: '选择 Alpha 历史兼容测试题' }).check()
    await recordList.locator('li', { hasText: '未交卷' }).getByRole('checkbox').check()
    page.once('dialog', dialog => dialog.dismiss())
    await remove.click()
    assert.equal(await recordList.getByRole('listitem').count(), 3)
    page.once('dialog', dialog => dialog.accept())
    await remove.click()
    await page.getByRole('status').getByText('已选 0 条').waitFor()
    assert.equal(await recordList.getByRole('listitem').count(), 1)
    await page.getByRole('button', { name: '取消选择' }).click()
    await recordList.getByRole('link', { name: /已交卷/ }).waitFor()
    await observer.reload()
    const otherList = observer.getByRole('list', { name: '本机学习记录' })
    await otherList.getByRole('link', { name: /已交卷/ }).waitFor()
    assert.equal(await otherList.getByText(stem, { exact: true }).count(), 0)
    assert.equal(await otherList.getByRole('link', { name: /未交卷/ }).count(), 0)
    await otherList.getByRole('button', { name: /^归档操作系统 1.*答疑/ }).waitFor()
    await observer.close()

    await checkOrdinaryVariant(page, base)
    assert.deepEqual(errors, [])
    await checkTwoTabs(browser)
    await checkSharedAnswer(browser)
    console.log(`PASS ${channel} ${width}px · Alpha 备份 / 草稿与续答 / 真实判分 / 重做 / 历史成绩 / 缺失提示 / 学科归档 / 批量删除 / 变式历史返回 / 复盘发送与重试 / 双标签草稿与答疑 / 删除后导出`)
  } finally {
    await browser.close()
  }
}
