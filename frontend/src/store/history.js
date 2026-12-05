import { defineStore } from 'pinia'
import { loadJSON, saveJSON, removeKey, uid } from '../utils/storage'
import { normalizeHistorySession, previewHistoryImport, historyExport } from '../utils/historyExchange'
import { buildChatMessages } from '../utils/chatMessages'

export const HISTORY_KEY = 'history:v1'
const KEY = HISTORY_KEY
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b)

function mergeMessages(previous, local, persisted) {
  const baseline = new Map(previous.map(message => [message.message_id, message]))
  const merged = new Map(persisted.map(message => [message.message_id, message]))
  for (const message of local) {
    const id = message.message_id
    if (!merged.has(id) || !same(message, baseline.get(id))) merged.set(id, message)
  }
  return [...merged.values()].sort((a, b) => a.created_at.localeCompare(b.created_at))
}

function mergeSession(previous, local, persisted) {
  const changes = Object.fromEntries(Object.entries(local)
    .filter(([key, value]) => key !== 'messages' && !same(value, previous?.[key])))
  return {
    ...persisted,
    ...changes,
    messages: mergeMessages(previous?.messages ?? [], local.messages, persisted.messages),
  }
}
function loadSessions(stored) {
  if (!Array.isArray(stored)) return []
  const sessions = stored.map(raw => {
    try { return normalizeHistorySession(raw) } catch { return null }
  }).filter(Boolean)
  // 旧版导入可能已经存下相同 ID 的会话，保留每条记录并解除 ID 冲突。
  const reservedIds = new Set(sessions.map(session => session.session_id))
  const seenIds = new Set()
  for (const session of sessions) {
    const id = session.session_id
    if (!seenIds.has(id)) {
      seenIds.add(id)
      continue
    }
    let suffix = 2
    while (reservedIds.has(id + '-' + suffix)) suffix++
    session.session_id = id + '-' + suffix
    reservedIds.add(session.session_id)
  }
  return sessions
}

/**
 * 本地问答历史（需求 F07）
 * 数据结构对齐开发基准·数据字典：Session(mode) — Message(role/content/model_source) — AnswerAttempt。
 * 会话与消息仅存 localStorage，支持导出 / 导入 / 清空。
 */
export const useHistoryStore = defineStore('history', {
  state: () => {
    const stored = loadJSON(KEY, [])
    return {
      sessions: loadSessions(stored),
      currentSessionId: null,
      persistenceError: '',
      savedSnapshot: JSON.stringify(stored),
      removedSessionIds: new Set()
    }
  },

  getters: {
    currentSession(state) {
      return state.sessions.find((s) => s.session_id === state.currentSessionId) || null
    },
    messagesForSession: (state) => (sessionId) => {
      const s = state.sessions.find((x) => x.session_id === sessionId)
      if (!s) return []
      return buildChatMessages(s.question_stem, s.messages || [], s.mode === 'guided' && s.answer_revealed === true)
    },
    currentMessages() {
      return this.messagesForSession(this.currentSessionId)
    }
  },

  actions: {
    sessionsForWrite(stored = loadJSON(KEY, [])) {
      if (JSON.stringify(stored) === this.savedSnapshot) return this.sessions

      // 合并本页自上次保存以来的改动，保留其他标签页新增和删除的记录。
      const previous = new Map(loadSessions(JSON.parse(this.savedSnapshot))
        .map(session => [session.session_id, session]))
      const persisted = loadSessions(stored)
      const updates = new Map(this.sessions
        .filter(session => !same(previous.get(session.session_id), session))
        .map(session => [session.session_id, session]))
      const existingIds = new Set(persisted.map(session => session.session_id))
      const newSessions = this.sessions.filter(session =>
        !previous.has(session.session_id) && !existingIds.has(session.session_id))
      return [...newSessions, ...persisted.map(session => {
        const id = session.session_id
        return updates.has(id) ? mergeSession(previous.get(id), updates.get(id), session) : session
      })]
    },

    adoptSessions(sessions, snapshot) {
      if (sessions !== this.sessions) {
        const ids = new Set(sessions.map(session => session.session_id))
        for (const session of loadSessions(JSON.parse(this.savedSnapshot))) {
          if (!ids.has(session.session_id)) this.removedSessionIds.add(session.session_id)
        }
        for (const id of ids) this.removedSessionIds.delete(id)
        if (!ids.has(this.currentSessionId)) this.currentSessionId = null
        this.sessions = sessions
      }
      this.savedSnapshot = snapshot
    },

    refreshFromStorage() {
      const stored = loadJSON(KEY, [])
      const snapshot = JSON.stringify(stored)
      if (snapshot !== this.savedSnapshot) this.adoptSessions(this.sessionsForWrite(stored), snapshot)
    },

    saveSessions(sessions) {
      if (!saveJSON(KEY, sessions)) {
        this.persistenceError = '历史未能写入浏览器，请先导出备份后重试。'
        return false
      }
      this.adoptSessions(sessions, JSON.stringify(sessions))
      this.persistenceError = ''
      return true
    },

    persist() {
      return this.saveSessions(this.sessionsForWrite())
    },

    /** 新旧页面共用的更新入口；省略的字段保留，显式传入的值才覆盖。 */
    upsertSession(input) {
      const id = input.session_id ?? input.sessionId ?? input.id
      const existing = this.sessions.find(s => s.session_id === id)
      const now = new Date().toISOString()
      const next = normalizeHistorySession({ ...input, session_id: id || uid('s'),
        created_at: existing?.created_at ?? now, updated_at: now }, existing)
      if (this.removedSessionIds.has(id)) return next
      if (existing) {
        next.messages = mergeMessages(existing.messages, next.messages, existing.messages)
        Object.assign(existing, next)
      } else this.sessions.unshift(next)
      this.currentSessionId = next.session_id
      this.persist()
      return this.currentSession ?? next
    },

    /** 新建会话（搜索成功后调用） */
    createSession({ mode, questionId = null, questionStem = '', matchType = '', userAnswer = '', userReasoning = '' }) {
      return this.upsertSession({ mode, questionId, stem: questionStem, matchType,
        userThought: userAnswer, userReasoning })
    },

    appendMessage(sessionId, partial) {
      const session = this.sessions.find((s) => s.session_id === sessionId)
      if (!session) return null
      const message = normalizeHistorySession({ session_id: sessionId, mode: session.mode,
        messages: [{ ...partial, message_id: uid('m'), created_at: new Date().toISOString() }] }).messages[0]
      session.messages.push(message)
      session.updated_at = message.created_at
      this.persist()
      return message
    },

    updateAnswerAttempt(sessionId, { user_answer, user_reasoning }) {
      const session = this.sessions.find((s) => s.session_id === sessionId)
      if (!session) return
      session.answer_attempt = {
        user_answer: user_answer ?? session.answer_attempt.user_answer,
        user_reasoning: user_reasoning ?? session.answer_attempt.user_reasoning
      }
      session.updated_at = new Date().toISOString()
      this.persist()
    },

    revealAnswer(sessionId) {
      const session = this.sessions.find((s) => s.session_id === sessionId)
      if (!session) return
      session.answer_revealed = true
      session.updated_at = new Date().toISOString()
      this.persist()
    },

    setCurrent(sessionId) {
      this.currentSessionId = this.sessions.some(s => s.session_id === sessionId) ? sessionId : null
    },

    removeSession(sessionId) {
      return this.removeSessions([sessionId])
    },

    removeSessions(sessionIds) {
      const selected = new Set(sessionIds)
      const remaining = this.sessionsForWrite().filter(session => !selected.has(session.session_id))
      if (!this.saveSessions(remaining)) return false
      for (const id of selected) this.removedSessionIds.add(id)
      return true
    },

    clearAll() {
      for (const session of this.sessions) this.removedSessionIds.add(session.session_id)
      this.sessions = []
      this.currentSessionId = null
      removeKey(KEY)
      this.savedSnapshot = '[]'
    },

    /** 导出：下载 JSON 文件 */
    exportJSON() {
      return historyExport(this.sessionsForWrite())
    },

    previewImport(text) {
      return previewHistoryImport(text, this.sessions)
    },

    confirmImport(preview) {
      // 预览后期间可能新增会话；确认时重新校验和去重，避免覆盖或重复。
      const current = previewHistoryImport({ version: 1, sessions: preview.candidates }, this.sessions)
      const added = current.candidates.length
      const merged = [...this.sessions, ...current.candidates]
      if (added) {
        // 另一个标签页可能已保存更新，当前列表不能覆盖它。
        if (JSON.stringify(loadJSON(KEY, [])) !== this.savedSnapshot) {
          throw new Error('学习记录已在其他标签页更新，请导出本页需要保留的记录，再刷新后重试')
        }
        if (!saveJSON(KEY, merged)) {
          throw new Error('浏览器存储写入失败，原有历史保持不变，请导出备份后重试')
        }
        this.sessions = merged
        for (const session of current.candidates) this.removedSessionIds.delete(session.session_id)
        this.savedSnapshot = JSON.stringify(merged)
        this.persistenceError = ''
      }
      return { added, skipped: preview.skipped.length + current.skipped.length,
        invalid: preview.invalid.length + current.invalid.length }
    },

    /** 导入：校验后合并（按 session_id 去重） */
    importJSON(text) {
      return this.confirmImport(this.previewImport(text)).added
    }
  }
})
