const MAX_CHAT_MESSAGES = 30
const RECENT_MESSAGES = 6

export function buildChatMessages(stem, messages, answerRevealed) {
  const access = answerRevealed
    ? [{ role: 'user', content: '我已主动选择查看答案，可以结合完整答案继续讲解。' }]
    : []
  const turns = messages.filter(message => message.content)
  const recent = turns.slice(-RECENT_MESSAGES)
  // 用户早前给出的条件和换题信号仍影响当前题，旧助手回复只保留最近几条。
  const olderUserTurns = turns.slice(0, -RECENT_MESSAGES).filter(message => message.role === 'user')
  const roomForOlderTurns = MAX_CHAT_MESSAGES - access.length - recent.length
  // 历史超限时，避免把原题接在不连续的对话前面，误把已经改过的旧条件当成当前条件。
  const canKeepStem = Boolean(stem) && olderUserTurns.length < roomForOlderTurns
  const opening = canKeepStem ? [{ role: 'user', content: stem }] : []
  return [...opening, ...access, ...olderUserTurns.slice(-roomForOlderTurns), ...recent]
    .map(({ role, content }) => ({ role, content }))
}
