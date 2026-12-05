<script setup>
import { computed, nextTick, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import MarkdownExport from '@/components/MarkdownExport.vue'
import WorkbenchComposer from '@/components/WorkbenchComposer.vue'
import { sendChat } from '@/api/endpoints'
import { errorText } from '@/api/errors'
import { useWjQuizStore } from '@/store/wjQuiz'
import { buildChatMessages } from '@/utils/chatMessages'
import { renderRich } from '@/utils/md'
import { uid } from '@/utils/id'

const props = defineProps({
  attempt: { type: Object, default: null },
  questions: { type: Array, required: true },
  questionId: { type: String, default: '' }
})
const quizStore = useWjQuizStore()
const open = ref(false)
const draft = ref('')
const intent = ref('concept')
const composer = ref(null)
const thread = ref(null)
const replyDraft = ref('')
const failure = ref(null)
const active = shallowRef(null)

const messages = computed(() => props.attempt?.reviewMessages ?? [])
const paused = computed(() => messages.value.at(-1)?.stopped ? messages.value.at(-1) : null)
const focusedQuestion = computed(() => active.value?.questionId || props.questionId)

function numberOf(questionId) {
  return props.questions.findIndex(item => item.questionId === questionId) + 1
}

const shownMessages = computed(() => {
  const pending = active.value
  const items = pending ? pending.messages : messages.value
  const visible = pending && replyDraft.value
    ? [...items, { id: pending.replyId, role: 'assistant', content: replyDraft.value }]
    : items
  return visible.map(message => ({
    ...message,
    ...(message.role === 'assistant' ? { html: renderRich(message.content) } : {})
  }))
})

function scrollToEnd() {
  if (thread.value) thread.value.scrollTop = thread.value.scrollHeight
}

watch(replyDraft, () => {
  const container = thread.value
  if (container && container.scrollHeight - container.scrollTop - container.clientHeight < 64) {
    void nextTick(scrollToEnd)
  }
})

function toggle() {
  open.value = !open.value
  if (open.value) void nextTick(() => composer.value?.focus())
}

function saveAssistant(task, content, stopped) {
  quizStore.saveReviewMessages(task.attemptId, [
    ...task.messages, { id: task.replyId, role: 'assistant', content, stopped }
  ])
}

function stop() {
  const task = active.value
  if (!task) return
  active.value = null
  saveAssistant(task, replyDraft.value, true)
  replyDraft.value = ''
  task.controller.abort()
}

async function requestReply(stopped = null) {
  // 刚提交的追问已经写入 store，此时父组件还没有刷新 attempt 属性。
  const attempt = quizStore.getAttempt(props.attempt?.attemptId)
  if (!attempt || active.value) return
  const turns = stopped ? attempt.reviewMessages.slice(0, -1) : attempt.reviewMessages.slice()
  const previous = turns.findLast(message => message.role === 'user')
  if (!previous) return

  const controller = new AbortController()
  const task = {
    controller, messages: turns, attemptId: attempt.attemptId,
    questionId: previous.questionId, replyId: stopped?.id ?? uid('quiz-review')
  }
  const prefix = stopped?.content ?? ''
  active.value = task
  replyDraft.value = prefix
  failure.value = null
  void nextTick(scrollToEnd)
  try {
    const reply = await sendChat({
      mode: 'direct',
      session_messages: buildChatMessages('', turns.map(message => ({
        role: message.role,
        content: message.role === 'user'
          ? '第 ' + numberOf(message.questionId) + ' 题 · ' + message.content
          : Array.from(message.content).slice(-8000).join('')
      })), false),
      ...(prefix ? { continue_from: prefix } : {}),
      quiz_review: {
        quiz_id: attempt.quizId, version: attempt.version, attempt_id: task.attemptId,
        question_id: task.questionId, answers: attempt.answers
      }
    }, { signal: controller.signal, onDelta: delta => {
      if (active.value === task) replyDraft.value += delta
    } })
    if (active.value === task) saveAssistant(task, reply.reply, false)
  } catch (error) {
    if (active.value === task) failure.value = errorText(error)
  } finally {
    if (active.value === task) {
      active.value = null
      replyDraft.value = ''
    }
  }
}

function submit() {
  const content = draft.value.trim()
  if (!content || !props.attempt || !props.questionId || active.value) return
  const saved = quizStore.saveReviewMessages(props.attempt.attemptId, [
    ...messages.value, { id: uid('quiz-review'), role: 'user', content, questionId: props.questionId }
  ])
  if (!saved) return
  draft.value = ''
  void requestReply()
}

onBeforeUnmount(stop)
</script>

<template>
  <div class="quiz-review">
    <div ref="thread" class="quiz-review-thread">
      <div class="wb-lane quiz-review-content">
        <slot />
        <section v-if="shownMessages.length || active || failure" class="quiz-review-messages" aria-label="本次小测问答">
          <template v-for="message in shownMessages" :key="message.id">
            <div v-if="message.role === 'user'" class="wb-user-message">
              <small class="wb-note">第 {{ numberOf(message.questionId) }} 题</small>
              <div>{{ message.content }}</div>
            </div>
            <article v-else class="wb-assistant" :class="{ 'wb-assistant-stopped': message.stopped }">
              <div v-if="message.content" class="wb-rich" v-html="message.html"></div>
              <MarkdownExport v-if="message.content && active?.replyId !== message.id" :markdown="message.content" />
              <p v-if="message.stopped" class="wb-note" role="status">已停止生成，可以继续提问。</p>
            </article>
          </template>
          <p v-if="active && !replyDraft" class="wb-note" role="status">正在生成讲解…</p>
          <div v-if="failure" class="wb-notice wb-warning" role="alert">
            {{ failure }} <button class="wb-link" type="button" @click="requestReply(paused)">重试</button>
          </div>
        </section>
      </div>
    </div>
    <footer v-if="attempt && questionId" class="wb-session-composer quiz-review-dock">
      <div class="wb-lane">
        <div class="quiz-review-dock-bar">
          <button v-if="!open" type="button" class="wb-secondary" aria-expanded="false"
            aria-controls="quiz-review-input" @click="toggle">
            <span class="wb-i wb-i-chat" aria-hidden="true"></span> 问 AI
          </button>
          <span v-if="open" class="quiz-review-dock-title">问 AI</span>
          <button v-if="open" type="button" class="wb-link" aria-expanded="true"
            aria-controls="quiz-review-input" @click="toggle">收起输入框 <span aria-hidden="true">⌃</span></button>
        </div>
        <div id="quiz-review-input" v-show="open">
          <WorkbenchComposer v-if="open" ref="composer" v-model="draft" v-model:intent="intent"
            compact :busy="!!active" :resumable="!!paused"
            placeholder="问问这道题，或复盘本次小测…"
            @send="submit" @stop="stop" @resume="requestReply(paused)">
            <template #tools><span class="wb-note">本次小测 · 第 {{ numberOf(focusedQuestion) }} 题</span></template>
          </WorkbenchComposer>
        </div>
      </div>
    </footer>
  </div>
</template>

<style scoped>
.quiz-review { display: flex; flex: 1; flex-direction: column; min-height: 0; }
.quiz-review-thread { flex: 1; min-height: 0; overflow: auto; }
.quiz-review-content { padding: 23px 0 27px; }
.quiz-review-messages { display: flex; flex-direction: column; gap: 14px; margin-top: 21px; padding-top: 18px; border-top: 1px solid var(--wb-border); }
.quiz-review-dock { flex: 0 0 auto; padding-bottom: max(12px, env(safe-area-inset-bottom)); }
.quiz-review-dock-bar { display: flex; align-items: center; justify-content: space-between; min-height: 31px; margin: 3px 0 6px; }
.quiz-review-dock-bar .wb-secondary { gap: 7px; }
.quiz-review-dock-title { font-size: 13px; font-weight: 650; }
@media (max-height: 560px) { .quiz-review-dock :deep(textarea) { max-height: 18vh; } }
</style>
