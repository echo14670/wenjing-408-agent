/**
 * 小测作答状态（Beta §08）。
 *
 * 数据分两层：
 *   - 保存本机草稿、成绩和交卷后的独立复盘对话；
 *   - 标准答案与解析由后端在交卷或主动查看时返回，出卷响应只包含题面。
 *
 * 与学习记录的边界（和龚巍斌约定）：本 store 暴露 getAttempt / listAttempts /
 * summaryOf，历史侧按 attempt_id 打开原草稿或固定成绩；小测不另建第二份会话存储。
 */
import { defineStore } from 'pinia'
import { onScopeDispose, ref } from 'vue'
import { isStorageAvailable, listKeys, readJSON, removeKey, writeJSON } from '@/utils/wjStorage'
import { STORAGE_PREFIX } from '@/constants/storageKeys'
import { uid } from '@/utils/id'
import { ATTEMPT_STATUS, attemptSummary, cleanAnswers } from '@/utils/quiz'

const LEGACY_KEY = `${STORAGE_PREFIX}:quiz:attempts`
const ATTEMPT_KEY_PREFIX = `${STORAGE_PREFIX}:quiz:attempt:`
const MAX_ATTEMPTS = 50
const MAX_REVIEW_MESSAGES = 24

function normalizeReviewMessages(messages) {
  if (!Array.isArray(messages)) return []
  return messages.filter(message =>
    typeof message?.id === 'string' && typeof message.content === 'string' &&
    ['user', 'assistant'].includes(message.role)
  ).slice(-MAX_REVIEW_MESSAGES)
}

function normalizeAttempt(id, item) {
  if (!item || typeof item !== 'object' || item.attemptId !== id) return null
  return {
    attemptId: id,
    quizId: String(item.quizId ?? 'co-memory-01'),
    version: String(item.version ?? '1'),
    title: String(item.title ?? ''),
    questionCount: Number(item.questionCount) || 0,
    answers: item.answers && typeof item.answers === 'object' ? { ...item.answers } : {},
    status: item.status === ATTEMPT_STATUS.submitted ? ATTEMPT_STATUS.submitted : ATTEMPT_STATUS.draft,
    score: Number(item.score) || 0,
    total: Number(item.total) || 0,
    result: item.result ?? null,
    reviewMessages: normalizeReviewMessages(item.reviewMessages),
    parentAttemptId: typeof item.parentAttemptId === 'string' ? item.parentAttemptId : '',
    parentQuestionId: typeof item.parentQuestionId === 'string' ? item.parentQuestionId : '',
    createdAt: Number(item.createdAt) || Date.now(),
    updatedAt: Number(item.updatedAt) || Date.now()
  }
}

function readLegacy() {
  const raw = readJSON(LEGACY_KEY)
  return raw && typeof raw === 'object' && !Array.isArray(raw) ? raw : {}
}

function readAttempt(id, legacy = readLegacy()) {
  return normalizeAttempt(id, readJSON(ATTEMPT_KEY_PREFIX + id)) ?? normalizeAttempt(id, legacy[id])
}

function loadAttempts() {
  const legacy = readLegacy()
  const ids = new Set(Object.keys(legacy))
  for (const key of listKeys()) {
    if (key.startsWith(ATTEMPT_KEY_PREFIX)) ids.add(key.slice(ATTEMPT_KEY_PREFIX.length))
  }
  const out = Object.create(null)
  for (const id of ids) {
    const item = readAttempt(id, legacy)
    if (item) out[id] = item
  }
  return out
}

function removeLegacyAttempt(id) {
  const legacy = readLegacy()
  if (!Object.hasOwn(legacy, id)) return
  delete legacy[id]
  if (Object.keys(legacy).length) writeJSON(LEGACY_KEY, legacy)
  else removeKey(LEGACY_KEY)
}

export const useWjQuizStore = defineStore('wjQuiz', () => {
  const attempts = ref(loadAttempts())
  const currentAttemptId = ref('')
  const storageOk = ref(isStorageAvailable())
  const unsaved = new Set()

  function persist(item) {
    const id = item.attemptId
    attempts.value[id] = item
    if (writeJSON(ATTEMPT_KEY_PREFIX + id, item) === 'ok') {
      unsaved.delete(id)
      removeLegacyAttempt(id)
    } else unsaved.add(id)
    storageOk.value = isStorageAvailable() && unsaved.size === 0
  }

  function latestAttempt(id) {
    return unsaved.has(id) ? getAttempt(id) : readAttempt(id)
  }

  function syncAttempt(id) {
    if (unsaved.has(id)) return
    const latest = readAttempt(id)
    if (latest) attempts.value[id] = latest
    else delete attempts.value[id]
  }

  function syncStorage(event) {
    if (event.storageArea !== window.localStorage) return
    if (event.key?.startsWith(ATTEMPT_KEY_PREFIX)) {
      syncAttempt(event.key.slice(ATTEMPT_KEY_PREFIX.length))
    } else if (event.key === null || event.key === LEGACY_KEY) {
      const latest = loadAttempts()
      for (const id of unsaved) latest[id] = attempts.value[id]
      attempts.value = latest
    }
  }

  if (typeof window !== 'undefined' && isStorageAvailable() && window.addEventListener) {
    window.addEventListener('storage', syncStorage)
    onScopeDispose(() => window.removeEventListener('storage', syncStorage))
  }

  /** 开始一次作答（重做也走这里，生成新 ID，旧记录保留） */
  function createAttempt({ quizId, version, title, questionCount, parentAttemptId = '', parentQuestionId = '' } = {}) {
    const id = uid('attempt')
    const now = Date.now()
    persist({
      attemptId: id,
      quizId: String(quizId ?? 'co-memory-01'),
      version: String(version ?? '1'),
      title: String(title ?? ''),
      questionCount: Number(questionCount) || 0,
      answers: {},
      status: ATTEMPT_STATUS.draft,
      score: 0,
      total: 0,
      result: null,
      reviewMessages: [],
      parentAttemptId,
      parentQuestionId,
      createdAt: now,
      updatedAt: now
    })
    currentAttemptId.value = id
    // 只保留最近 50 次，避免 localStorage 无限增长；旧备份导出仍兼容
    if (!unsaved.has(id)) {
      const otherAttempts = Object.values(loadAttempts())
        .filter(item => item.attemptId !== id).sort((a, b) => b.updatedAt - a.updatedAt)
      for (const stale of otherAttempts.slice(MAX_ATTEMPTS - 1)) removeAttempt(stale.attemptId)
    }
    return attempts.value[id]
  }

  /** 记录一个选项；交卷后不再改动，保证成绩与作答一致 */
  function saveAnswer(attemptId, questionId, letter) {
    const attempt = latestAttempt(attemptId)
    if (!attempt || attempt.status === ATTEMPT_STATUS.submitted) return false
    if (!questionId || !letter) return false
    attempt.answers = { ...attempt.answers, [questionId]: String(letter).toUpperCase() }
    attempt.updatedAt = Date.now()
    persist(attempt)
    return true
  }

  /** 只写入后端判分结果，不在前端算分 */
  function markSubmitted(attemptId, result, questions = []) {
    const attempt = latestAttempt(attemptId)
    if (!attempt) return false
    if (attempt.status === ATTEMPT_STATUS.submitted) {
      attempts.value[attemptId] = attempt
      return false
    }
    attempt.questionCount = questions.length || attempt.questionCount
    const gradedAnswers = Object.fromEntries((result?.results ?? []).map(item => [item.questionId, item.selected]))
    attempt.answers = cleanAnswers(gradedAnswers, questions)
    attempt.status = ATTEMPT_STATUS.submitted
    attempt.score = Number(result?.score) || 0
    attempt.total = Number(result?.total) || questions.length || 0
    attempt.result = result ?? null
    attempt.updatedAt = Date.now()
    persist(attempt)
    return true
  }

  function saveReviewMessages(attemptId, messages) {
    const attempt = latestAttempt(attemptId)
    if (attempt?.status !== ATTEMPT_STATUS.submitted) return false
    const merged = new Map(attempt.reviewMessages.map(message => [message.id, message]))
    for (const message of normalizeReviewMessages(messages)) merged.set(message.id, message)
    attempt.reviewMessages = Array.from(merged.values()).slice(-MAX_REVIEW_MESSAGES)
    attempt.updatedAt = Date.now()
    persist(attempt)
    return true
  }

  function getAttempt(attemptId) {
    return attemptId ? attempts.value[attemptId] ?? null : null
  }

  /** 按题组列出记录，新的在前：未交卷和已交卷都能找回 */
  function listAttempts(quizId = null) {
    return Object.values(attempts.value)
      .filter(item => !quizId || item.quizId === quizId)
      .slice()
      .sort((a, b) => b.updatedAt - a.updatedAt)
  }

  function summaryOf(attemptId) {
    return attemptSummary(getAttempt(attemptId))
  }

  function setCurrent(attemptId) {
    if (attemptId && attempts.value[attemptId]) currentAttemptId.value = attemptId
  }

  function removeAttempt(attemptId) {
    if (!attempts.value[attemptId] && !latestAttempt(attemptId)) return false
    removeLegacyAttempt(attemptId)
    removeKey(ATTEMPT_KEY_PREFIX + attemptId)
    unsaved.delete(attemptId)
    storageOk.value = isStorageAvailable() && unsaved.size === 0
    delete attempts.value[attemptId]
    if (currentAttemptId.value === attemptId) currentAttemptId.value = ''
    return true
  }

  return {
    attempts,
    currentAttemptId,
    storageOk,
    createAttempt,
    saveAnswer,
    markSubmitted,
    saveReviewMessages,
    getAttempt,
    listAttempts,
    summaryOf,
    setCurrent,
    removeAttempt
  }
})
