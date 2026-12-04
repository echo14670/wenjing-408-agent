import assert from 'node:assert/strict'
import { createServer } from 'vite'
import { createPinia, setActivePinia } from 'pinia'
import { createSSRApp } from 'vue'
import { renderToString } from 'vue/server-renderer'

const stored = new Map()
globalThis.localStorage = {
  getItem: k => stored.get(k) ?? null,
  setItem: (k, v) => stored.set(k, String(v)),
  removeItem: k => stored.delete(k),
  key: i => [...stored.keys()][i],
  get length() { return stored.size }
}
globalThis.window = { localStorage }
const server = await createServer({ server: { middlewareMode: true }, appType: 'custom' })
let failures = 0
try {
  const mod = path => server.ssrLoadModule('/src/' + path)
  const { http } = await mod('api/http.js')
  const { useAnswerFlow } = await mod('composables/useAnswerFlow.js')
  const { useSessionStore } = await mod('store/session.js')
  const { useWjPracticeStore } = await mod('store/wjPractice.js')
  const { useHistoryStore } = await mod('store/history.js')
  const { useMaterialsStore } = await mod('store/materials.js')
  const { useMockStore } = await mod('store/mock.js')
  const { useSearchStore } = await mod('store/search.js')
  const { useStepParser } = await mod('composables/useStepParser.js')
  const { uploadFile } = await mod('api/endpoints.js')
  const stem = '一道用户自己输入的网络题，条件与 Cache 无关'
  const question = { question_id: 'NET-1', subject: '计算机网络', stem, answer: 'B', solution: '1. 检查路由前缀\n2. 选择最长匹配', review_state: 'verified', source_ref: '团队原创网络题' }
  async function check(name, run) {
    stored.clear()
    setActivePinia(createPinia())
    useMockStore().setMode('backend')
    const session = useSessionStore()
    const history = useHistoryStore()
    const materials = useMaterialsStore()
    const requests = []
    let match = 'miss'
    let failChat = false
    let holdChat = false
    const pendingChat = []
    http.defaults.adapter = async config => {
      const body = typeof config.data === 'string' ? JSON.parse(config.data) : config.data
      requests.push({ url: config.url, body })
      if (config.url.startsWith('/question/')) throw { isAxiosError: true, response: { status: 404, data: {} } }
      if (config.url === '/chat' && failChat) throw { isAxiosError: true, response: { status: 503, data: {} } }
      if (config.url === '/chat' && holdChat) {
        // 挂起答疑，模拟生成中；release() 再返回一个“迟到的回复”。
        return new Promise(resolve => pendingChat.push(() => resolve({
          data: { reply: '迟到的旧回复', tool_result: '', citations: [] },
          status: 200, statusText: 'OK', headers: {}, config
        })))
      }
      const data = config.url === '/search'
        ? { match_type: match, question_data: match === 'original' ? question : null, similar_questions: match === 'similar' ? [{ question_id: 'REF-2', stem: '仅供参考的另一道题' }] : [] }
        : config.url === '/upload' ? { task_id: 'empty-upload', extracted_text: '', failure_details: ['未能识别文件'] }
          : { reply: (body?.continue_from ?? '') + '请先列出你需要比较的网络前缀条件。', tool_result: '', citations: [] }
      return { data, status: 200, statusText: 'OK', headers: {}, config }
    }
    try {
      await run({ session, history, materials, requests, flow: useAnswerFlow(),
        setMatch: v => { match = v }, setFail: v => { failChat = v },
        setHold: v => { holdChat = v },
        release: () => { const list = pendingChat.splice(0); list.forEach(fn => fn()); return list.length } })
      console.log('PASS ' + name)
    } catch (e) { failures++; console.error('FAIL ' + name + ': ' + e.message) }
  }
  await check('首次未命中答疑携带用户原题，空资料/来源/工具保持为空', async ({ flow, requests, session, materials }) => {
    await flow.load({ q: stem, mode: 'guided', scenario: 'auto' })
    const body = requests.find(r => r.url === '/chat')?.body
    assert.equal(body.session_messages[0].content, stem)
    assert.equal(body.question_id, null)
    assert.deepEqual(body.context_chunks, [])
    assert.equal(materials.items.length, 0)
    assert.deepEqual(session.lastReply.citations, [])
    assert.ok(!session.lastReply.toolResult)
    assert.equal(session.status, 'miss')
  })
  await check('相似候选不绑定为原题，用户仍可围绕自己的题干追问', async ({ flow, requests, setMatch }) => {
    setMatch('similar')
    await flow.load({ q: stem, mode: 'guided' })
    assert.ok(await flow.followUp('请解释我的原题条件'))
    const chats = requests.filter(r => r.url === '/chat')
    assert.equal(chats.length, 2)
    for (const r of chats) {
      assert.equal(r.body.question_id, null)
      assert.equal(r.body.session_messages[0].content, stem)
    }
  })
  await check('新页面记录进入现有历史，现有个人资料进入答疑上下文', async ({ flow, history, materials, requests }) => {
    materials.addFromUpload({ title: '我的网络笔记', file_type: 'text', extracted_text: '网络前缀比较应采用最长匹配。' })
    await flow.load({ q: stem, mode: 'direct' })
    assert.equal(history.sessions.length, 1)
    assert.equal(history.currentSession.question_stem, stem)
    assert.ok(history.currentSession.messages.some(m => m.role === 'assistant'))
    assert.ok(requests.find(r => r.url === '/chat').body.context_chunks.some(c => c.includes('最长匹配')))
  })
  await check('长对话保留原题和主动查看答案的意图', async ({ flow, session, requests }) => {
    await flow.load({ q: stem, mode: 'guided' })
    flow.revealAnswer()
    for (let i = 0; i < 9; i++) session.addMessage({ role: i % 2 ? 'assistant' : 'user', content: '消息' + i })
    await flow.followUp('现在结合完整答案解释')
    const body = requests.filter(r => r.url === '/chat').at(-1).body
    assert.equal(body.session_messages[0].content, stem)
    assert.ok(body.session_messages.some(m => m.content.includes('我已主动选择查看答案')))
    assert.ok(body.session_messages.length <= 30)
  })
  await check('长对话和恢复历史继续发送早期的改参及换题信息', async ({ flow, history, session, requests }) => {
    const original = 'Cache 容量 32 KB，四路组相联，块大小 64 B，求组索引位数'
    const change = '如果块大小换成 128 B，索引是多少位？'
    const newTopic = '换个问题，TLB 有什么用？'
    await flow.load({ q: original, mode: 'guided' })
    await flow.followUp(change)
    await flow.followUp(newTopic)
    for (let i = 0; i < 16; i++) {
      session.addMessage({ role: 'user', content: '这一段的疑问 ' + i })
      session.addMessage({ role: 'assistant', content: '解释 ' + i })
    }
    const id = session.historyId
    await flow.followUp('能再说说为什么吗？')
    assert.equal(flow.resume(id), true)
    await flow.followUp('请从上一步讲起')
    const chat = requests.filter(r => r.url === '/chat').at(-1).body.session_messages
    const users = chat.filter(message => message.role === 'user').map(message => message.content)
    assert.equal(users[0], original)
    assert.equal(users[1], change)
    assert.equal(users[2], newTopic)
    assert.equal(users.at(-1), '请从上一步讲起')
    assert.ok(chat.length <= 30)
    assert.ok(chat.filter(message => message.role === 'assistant').length <= 3)
    assert.ok(history.messagesForSession(id).some(message => message.content === change))
    assert.ok(history.messagesForSession(id).some(message => message.content === newTopic))
    for (let i = 0; i < 32; i++) session.addMessage({ role: 'user', content: '继续追问 ' + i })
    await flow.followUp('请总结到目前为止的推导')
    const capped = requests.filter(r => r.url === '/chat').at(-1).body.session_messages
    assert.equal(capped.length, 30)
    assert.ok(capped.every(message => message.content !== original))
    assert.equal(capped.at(-1).content, '请总结到目前为止的推导')
  })
  await check('追问失败重试不会新增重复用户消息', async ({ flow, session, setFail }) => {
    await flow.load({ q: stem, mode: 'direct' })
    setFail(true)
    assert.equal(await flow.followUp('这一步为什么'), false)
    setFail(false)
    await flow.retryChat()
    assert.equal(session.messages.filter(m => m.role === 'user' && m.content === '这一步为什么').length, 1)
    assert.equal(session.chatStatus, 'success')
  })
  await check('搜索入口已有结果复用同一会话，不重复检索', async ({ flow, history, requests, session }) => {
    const previous = history.createSession({ mode: 'guided', questionStem: stem, userAnswer: '我的网络思路', matchType: 'original', questionId: question.question_id })
    useSearchStore().setResult({ match_type: 'original', question_data: question, similar_questions: [], source: 'backend' }, { raw_input: stem, input_type: 'image' })
    await flow.load({ q: stem, mode: 'guided', sessionId: previous.session_id })
    assert.equal(requests.filter(r => r.url === '/search').length, 0)
    assert.equal(history.sessions.length, 1)
    assert.equal(session.myThought, '我的网络思路')
    assert.equal(requests.find(r => r.url === '/chat').body.question_id, question.question_id)
  })
  await check('历史恢复重建结果和上下文，不停留加载态、不重复调用模型', async ({ flow, session, requests }) => {
    await flow.load({ q: stem, mode: 'guided' })
    flow.revealAnswer()
    session.reset()
    const count = requests.length
    await useAnswerFlow().load({ q: stem, mode: 'guided', allowRestore: true })
    assert.equal(requests.length, count)
    assert.equal(session.status, 'miss')
    assert.ok(session.result)
    assert.equal(session.answerRevealed, true)
    assert.ok(session.messages.length)
  })
  await check('切换教学模式保留原有对话及查看答案状态', async ({ flow, session, history, requests }) => {
    await flow.load({ q: stem, mode: 'guided' })
    await flow.followUp('我已经完成前缀比较，请看我的思路')
    flow.revealAnswer()
    const oldIds = session.messages.map(m => m.id)
    const id = session.historyId
    await flow.ensure({ q: stem, mode: 'direct', sessionId: id, allowRestore: true })
    assert.ok(oldIds.every(id => session.messages.some(m => m.id === id)))
    assert.equal(session.answerRevealed, true)
    assert.equal(history.currentSession.session_id, id)
    assert.ok(requests.filter(r => r.url === '/chat').at(-1).body.session_messages.some(m => m.content.includes('已经完成前缀比较')))
  })
  await check('反复切换模式不持续增加回复', async ({ flow, session, requests }) => {
    await flow.load({ q: stem, mode: 'direct' })
    const id = session.historyId
    await flow.ensure({ q: stem, mode: 'guided', sessionId: id, allowRestore: true })
    const count = session.messages.length
    const calls = requests.length
    for (const mode of ['direct', 'guided', 'direct', 'guided', 'direct']) {
      await flow.ensure({ q: stem, mode, sessionId: id, allowRestore: true })
      assert.equal(session.messages.length, count)
      assert.equal(requests.length, calls)
      assert.equal(session.mode, mode)
    }
    session.reset()
    await flow.ensure({ q: stem, mode: 'direct', sessionId: id, allowRestore: true })
    assert.equal(session.messages.length, count)
    assert.equal(requests.length, calls)
  })
  await check('停止生成保留已显示文字，迟到回复不写入且可继续追问', async ({ flow, session, setHold, release }) => {
    setHold(true)
    const pending = flow.load({ q: stem, mode: 'direct', fresh: true })
    await new Promise(resolve => setTimeout(resolve, 30))
    assert.equal(session.chatStatus, 'loading')
    flow.replyDraft.value = 'Cache 组数等于总行数除以路数'
    assert.equal(flow.stopChat(), true)
    assert.equal(session.chatStatus, 'stopped')
    const kept = session.messages.filter(m => m.stopped)
    assert.equal(kept.length, 1)
    assert.ok(kept[0].content.includes('总行数除以路数'))
    assert.equal(flow.replyDraft.value, '')
    assert.equal(session.canFollowUp, true)
    release()
    await pending
    await new Promise(resolve => setTimeout(resolve, 20))
    assert.ok(!session.messages.some(m => m.content.includes('迟到的旧回复')))
    setHold(false)
    assert.equal(await flow.followUp('继续讲下一步'), true)
    assert.equal(session.chatStatus, 'success')
  })
  await check('同题另开会话不读取上一条会话的消息、作答与请求内容', async ({ flow, session, history, requests }) => {
    await flow.load({ q: stem, mode: 'direct', fresh: true })
    const first = session.historyId
    flow.revealAnswer()
    session.myThought = 'A'
    await flow.followUp('会话甲校验')
    assert.equal(session.chatStatus, 'success')

    await flow.load({ q: stem, mode: 'direct', fresh: true })
    const second = session.historyId
    assert.ok(first && second && first !== second)
    assert.equal(session.myThought, '')
    assert.equal(session.answerRevealed, false)
    assert.ok(!session.messages.some(m => m.content.includes('会话甲校验')))
    const payload = requests.filter(r => r.url === '/chat').at(-1).body
    assert.ok(!payload.session_messages.some(m => m.content.includes('会话甲校验')))
    assert.equal(payload.user_answer, '')

    assert.equal(flow.resume(first), true)
    assert.equal(session.historyId, first)
    assert.ok(session.messages.some(m => m.content.includes('会话甲校验')))
    assert.equal(session.myThought, 'A')
    assert.equal(history.sessions.find(s => s.session_id === second).messages
      .some(m => m.content.includes('会话甲校验')), false)
  })
  await check('同一会话切换讲解方式后仍可继续追问', async ({ flow, session, requests }) => {
    await flow.load({ q: stem, mode: 'guided' })
    const id = session.historyId
    flow.setPracticeMode('direct')
    assert.equal(await flow.followUp('同一会话换模式继续问'), true)
    const body = requests.filter(r => r.url === '/chat').at(-1).body
    assert.equal(body.mode, 'direct')
    assert.equal(body.session_messages[0].content, stem)
    assert.equal(session.historyId, id)
  })
  await check('停止后的回复写入历史，刷新恢复仍标记已停止', async ({ flow, session, setHold, release }) => {
    setHold(true)
    const pending = flow.load({ q: stem, mode: 'direct', fresh: true })
    await new Promise(resolve => setTimeout(resolve, 30))
    flow.replyDraft.value = '已经生成一半的讲解'
    assert.equal(flow.stopChat(), true)
    release()
    await pending
    const sid = session.historyId
    assert.ok(sid)
    const restored = useAnswerFlow()
    session.reset()
    await restored.load({ q: stem, mode: 'direct', sessionId: sid, allowRestore: true })
    assert.equal(session.chatStatus, 'stopped')
    assert.ok(session.messages.some(m => m.stopped && m.content.includes('已经生成一半')))
  })

  await check('被中断的回答恢复后续写在同一条消息，失败后仍可继续',
    async ({ flow, session, requests, setHold, release, setFail }) => {
      setHold(true)
      const pending = flow.load({ q: stem, mode: 'direct', fresh: true })
      await new Promise(resolve => setTimeout(resolve, 30))
      flow.replyDraft.value = '已经写出的第一步。\n'
      assert.ok(flow.stopChat())
      release()
      await pending
      const sid = session.historyId
      const paused = session.messages.at(-1)
      const prefix = paused.content
      const restored = useAnswerFlow()
      assert.ok(restored.resume(sid))
      assert.equal(restored.canContinue.value, true)

      setHold(false)
      setFail(true)
      assert.equal(await restored.continueChat(), false)
      assert.equal(restored.canContinue.value, true)
      assert.equal(session.messages.at(-1).content, prefix)

      setFail(false)
      assert.equal(await restored.continueChat(), true)
      const resumed = requests.filter(r => r.url === '/chat').at(-1).body
      assert.equal(resumed.continue_from, prefix)
      assert.deepEqual(resumed.session_messages, [{ role: 'user', content: stem }])
      assert.equal(session.historyId, sid)
      assert.equal(session.messages.length, 1)
      assert.equal(session.messages[0].id, paused.id)
      assert.ok(session.messages[0].content.startsWith('已经写出的第一步。\n'))
      assert.equal(session.messages[0].stopped, false)
      assert.equal(restored.canContinue.value, false)
    })
  await check('未收到文字就停止时，继续会重新请求这轮引导而不添加追问',
    async ({ flow, session, requests, setHold, release }) => {
      setHold(true)
      const pending = flow.load({ q: stem, mode: 'guided', fresh: true })
      await new Promise(resolve => setTimeout(resolve, 30))
      assert.ok(flow.stopChat())
      release()
      await pending
      assert.ok(flow.canContinue.value)
      setHold(false)
      assert.ok(await flow.continueChat())
      assert.equal(session.messages.length, 1)
      assert.equal(session.messages[0].kind, 'hint')
      const resumed = requests.filter(r => r.url === '/chat').at(-1).body
      assert.equal(resumed.continue_from, undefined)
      assert.deepEqual(resumed.session_messages, [{ role: 'user', content: stem }])
    })

  await check('旧历史没有检索快照时继续答疑不覆盖已有消息', async ({ flow, history, session }) => {
    const old = history.createSession({ mode: 'guided', questionStem: stem })
    history.appendMessage(old.session_id, { role: 'user', content: '旧会话中的思路' })
    history.appendMessage(old.session_id, { role: 'assistant', content: '旧会话中的提示' })
    await flow.load({ q: stem, mode: 'guided', sessionId: old.session_id, allowRestore: true })
    assert.ok(session.messages.some(m => m.content === '旧会话中的思路'))
    assert.ok(history.currentSession.messages.some(m => m.content === '旧会话中的提示'))
  })
  await check('失败追问刷新恢复后仍显示错误并可重试', async ({ flow, session, requests, setFail }) => {
    await flow.load({ q: stem, mode: 'guided' })
    setFail(true)
    await flow.followUp('这条追问暂时没有回答')
    const sid = session.historyId
    session.reset()
    const count = requests.length
    const restored = useAnswerFlow()
    await restored.load({ q: stem, mode: 'guided', sessionId: sid, allowRestore: true })
    assert.equal(requests.length, count)
    assert.equal(session.chatStatus, 'error')
    assert.ok(session.chatError)
    setFail(false)
    await restored.retryChat()
    assert.equal(session.chatStatus, 'success')
    assert.equal(session.messages.filter(m => m.content === '这条追问暂时没有回答').length, 1)
  })
  await check('真实上传失败保持空文本和失败信息', async () => {
    const res = await uploadFile(new Blob(['invalid'], { type: 'text/plain' }))
    assert.equal(res.extractedText, '')
    assert.deepEqual(res.failures, ['未能识别文件'])
  })
  await check('真实题目解析不套 Cache 模板或分段图', async () => {
    const parser = useStepParser()
    assert.deepEqual(parser.stepsFor('original', '', 'direct', 'B'), [])
    assert.deepEqual(parser.segmentsFor('64位 Cache 标记和组索引如何划分'), [])
    assert.ok(parser.stepsFor('miss', '1. 检查网络前缀\n2. 采用最长匹配', 'direct').every(s => !s.detail.includes('Cache')))
  })

  await check('超时重试成功后确认只保存一份资料', async ({ materials }) => {
    const payload = {
      title: '讲义.pdf', file_type: 'text',
      extracted_text: '重试场景下的同一份正文，内容完全一致。', subject: 'co'
    }
    // 模拟首次确认 + 超时后重试成功再次确认同一内容
    const first = materials.addFromUpload(payload)
    const second = materials.addFromUpload(payload)
    assert.equal(first.material_id, second.material_id)
    assert.equal(materials.items.length, 1)
    const exchange = materials.exportExchangeText()
    materials.clearAll()
    materials.confirmImport(materials.previewImport(exchange).candidates)
    assert.equal(materials.items[0].subject, 'co')
    materials.addFromUpload({ ...payload, subject: 'other' })
    assert.equal(materials.items.length, 1)
    assert.equal(materials.items[0].subject, 'other')
  })

  const practiceCandidate = {
    id: 'COP005',
    subject: '计算机组成原理',
    chapter: '存储器层次结构',
    stem: '某计算机采用直接映射，标记字段的位数是（　）。',
    options: ['A. 14 位', 'B. 18 位'],
    answer: 'A',
    solution: '标记位数等于主存块号位数减去 Cache 行号位数。',
    reviewState: 'verified',
    scope: 'chapter'
  }

  await check('摘要相似题必须有有效详情，失败保留原会话，重试才打开新题', async ({ flow, session, history, requests, setMatch }) => {
    setMatch('similar')
    await flow.load({ q: stem, mode: 'guided' })
    const originalId = session.historyId
    const original = JSON.stringify(history.sessions)
    const similar = session.similar[0]
    const candidate = { id: similar.id, stem: similar.text, requiresDetail: true }
    const detail = {
      ...question, question_id: similar.id, stem: '完整的相似题题干',
      options: ['A. 第一项', 'B. 第二项'], review_state: 'verified'
    }
    const adapter = http.defaults.adapter
    const detailPath = '/question/' + similar.id
    let status = 404
    let body
    http.defaults.adapter = async config => {
      if (config.url !== detailPath) return adapter(config)
      requests.push({ url: config.url })
      if (status !== 200) throw { isAxiosError: true, response: { status, data: {} } }
      return { data: body, status: 200, statusText: 'OK', headers: {}, config }
    }

    const initialCalls = requests.length
    const failedResponses = [
      [404, null],
      [500, null],
      [200, { question_id: similar.id, stem: similar.text }],
      [200, { ...detail, question_id: 'WRONG-ID' }]
    ]
    for ([status, body] of failedResponses) {
      assert.equal(await flow.startPractice(candidate), false)
      assert.ok(flow.similarFailure.value.error.message)
      assert.equal(flow.similarFailure.value.candidate.id, similar.id)
      assert.equal(session.historyId, originalId)
      assert.equal(session.status, 'similar')
      assert.equal(session.rawInput, stem)
      assert.equal(JSON.stringify(history.sessions), original)
      assert.equal(useWjPracticeStore().switching, false)
    }
    assert.deepEqual(requests.slice(initialCalls).map(r => r.url), failedResponses.map(() => detailPath))

    body = detail
    assert.equal(await flow.startPractice(flow.similarFailure.value.candidate), true)
    await new Promise(setImmediate)
    assert.equal(flow.similarFailure.value, null)
    assert.notEqual(session.historyId, originalId)
    assert.equal(session.rawInput, detail.stem)
    assert.equal(session.question.reviewState, 'verified')
    assert.deepEqual(session.question.options, detail.options)
    assert.equal(history.sessions.length, 2)
    assert.equal(JSON.stringify(history.sessions.find(s => s.session_id === originalId)), JSON.stringify(JSON.parse(original)[0]))
    assert.equal(requests.at(-1).body.question_id, similar.id)
  })

  await check('直接讲解模式切题保留模式，主动揭示前隐藏完整回复和答案', async ({ flow, session, setMatch }) => {
    setMatch('original')
    await flow.load({ q: stem, mode: 'direct' })
    await flow.startPractice(practiceCandidate)
    await new Promise(setImmediate)

    assert.equal(session.mode, 'direct')
    assert.equal(session.question.questionId, practiceCandidate.id)
    assert.equal(session.answerCollapsed, true)
    assert.equal(session.visibleMessages.length, 0)

    flow.revealAnswer()
    assert.equal(session.answerCollapsed, false)
    assert.equal(session.visibleMessages.at(-1)?.kind, 'final')
  })
  await check('详情缺失且答疑返回 503 时保留新题，重试只请求答疑', async ({ flow, session, requests, setMatch, setFail }) => {
    setMatch('original')
    await flow.load({ q: stem, mode: 'guided' })
    setFail(true)
    assert.equal(await flow.startPractice(practiceCandidate), true)
    await new Promise(setImmediate)

    const practice = useWjPracticeStore()
    const newId = session.historyId
    assert.equal(session.status, 'success')
    assert.equal(session.chatStatus, 'error')
    assert.equal(session.question.questionId, practiceCandidate.id)
    assert.deepEqual(practice.doneIds, [question.question_id])
    assert.equal(practice.switching, false)

    setFail(false)
    const count = requests.length
    await flow.retryChat()
    assert.deepEqual(requests.slice(count).map(request => request.url), ['/chat'])
    assert.equal(session.historyId, newId)
    assert.equal(session.chatStatus, 'success')
    assert.deepEqual(practice.doneIds, [question.question_id])
  })
  await check('首次答疑失败的练习历史刷新后直接恢复原题和会话', async ({ flow, session, requests, setFail }) => {
    setFail(true)
    await flow.startPractice(practiceCandidate)
    await new Promise(setImmediate)
    const sid = session.historyId
    session.reset()
    const count = requests.length
    await flow.load({ q: practiceCandidate.stem, mode: 'guided', sessionId: sid, allowRestore: true })

    assert.equal(requests.length, count)
    assert.equal(session.historyId, sid)
    assert.equal(session.status, 'success')
    assert.equal(session.chatStatus, 'error')
    assert.equal(session.result.fromPractice, true)
  })
  await check('较晚的详情响应不会覆盖新的检索或锁住下一次切题', async ({ flow, session, setMatch }) => {
    setMatch('original')
    const baselineAdapter = http.defaults.adapter
    let finishDetail
    const detailPending = new Promise(resolve => { finishDetail = resolve })
    http.defaults.adapter = async config => {
      if (config.url.startsWith('/question/')) await detailPending
      return baselineAdapter(config)
    }
    const switching = flow.startPractice(practiceCandidate)
    try {
      await flow.load({ q: stem, mode: 'guided' })
    } finally {
      finishDetail()
    }

    assert.equal(await switching, false)
    assert.equal(session.question.questionId, question.question_id)
    assert.equal(useWjPracticeStore().switching, false)
  })

  await check('待补充详情期间不发送旧题追问，迟到的旧答疑不串入新题', async ({ flow, session, requests, setMatch }) => {
    setMatch('original')
    await flow.load({ q: stem, mode: 'guided' })
    const adapter = http.defaults.adapter
    let finishDetail
    const detailPending = new Promise(resolve => { finishDetail = resolve })
    http.defaults.adapter = async config => {
      if (config.url.startsWith('/question/')) await detailPending
      return adapter(config)
    }
    const switching = flow.startPractice(practiceCandidate)
    const count = requests.length
    try {
      assert.equal(await flow.followUp('这是旧题专属追问'), false)
      assert.equal(await flow.retryChat(), false)
      assert.equal(requests.length, count)
    } finally {
      finishDetail()
    }
    assert.equal(await switching, true)
    await new Promise(setImmediate)
    assert.equal(session.questionId, practiceCandidate.id)
    assert.ok(!session.messages.some(message => message.content === '这是旧题专属追问'))
  })
  await check('按 sid 进入直接讲解页面时恢复引导练习，保持未揭示', async ({ flow, session, requests, setFail }) => {
    setFail(true)
    await flow.startPractice(practiceCandidate)
    await new Promise(setImmediate)
    const sid = session.historyId
    session.reset()
    const count = requests.length
    await flow.load({ q: practiceCandidate.stem, mode: 'direct', sessionId: sid, allowRestore: true })
    assert.equal(requests.length, count)
    assert.equal(session.historyId, sid)
    assert.equal(session.result.fromPractice, true)
    assert.equal(session.mode, 'direct')
    assert.equal(session.answerCollapsed, true)
  })


  await check('已作答和已主动揭示的旧历史会排除，示例与未作答会话不计入', async ({ history }) => {
    history.createSession({ mode: 'guided', questionId: 'COP004', questionStem: '已作答', matchType: 'original', userAnswer: 'A' })
    const revealed = history.createSession({ mode: 'guided', questionId: 'COP005', questionStem: '已揭示', matchType: 'original' })
    history.revealAnswer(revealed.session_id)
    history.createSession({ mode: 'guided', questionId: 'COP006', questionStem: '只查看题干', matchType: 'original' })
    const demo = history.createSession({ mode: 'guided', questionId: 'Q-CACHE-033', questionStem: '旧示例', matchType: 'original', userAnswer: 'A' })
    demo.result_snapshot = { fromMockFallback: true }

    const practice = useWjPracticeStore()
    practice.markDone('COP007')
    assert.deepEqual(new Set(practice.doneIds), new Set(['COP004', 'COP005', 'COP007']))
  })

  await check('真实练习题面渲染所有选项和实际推荐范围', async () => {
    const { default: PracticeQuestionBrief } = await mod('components/answer/PracticeQuestionBrief.vue')
    const html = await renderToString(createSSRApp(PracticeQuestionBrief, {
      question: practiceCandidate,
      meta: { scope: 'chapter' }
    }))
    for (const option of practiceCandidate.options) assert.ok(html.includes(option))
    assert.ok(html.includes('同章节练习'))
  })
} finally { await server.close() }
if (failures) process.exitCode = 1
