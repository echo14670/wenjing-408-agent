<script setup>
import { computed, onBeforeUnmount, ref } from 'vue'
import UiIcon from '@/components/ui/UiIcon.vue'
import { sendChat } from '@/api/endpoints'
import { fetchQuizSolution, generateQuizVariant } from '@/api/quiz'
import { errorText } from '@/api/errors'
import { renderRich } from '@/utils/md'

const props = defineProps({
  quiz: { type: Object, required: true },
  question: { type: Object, required: true },
  selection: { type: String, default: '' },
  submitted: { type: Boolean, default: false }
})
const emit = defineEmits(['variant'])
const variantLabel = computed(() => props.question.variantKind === 'bank' ? '练一道同考点题' : '练一道同考点变式')
const busy = ref('')
const error = ref('')
const hint = ref('')
const solution = ref(null)
const disclosure = ref(false)
const solutionHtml = computed(() => renderRich(solution.value?.solution ?? ''))
const hintHtml = computed(() => renderRich(hint.value))
let controller

onBeforeUnmount(() => controller?.abort())

async function run(action, work) {
  if (busy.value) return
  controller = new AbortController()
  const { signal } = controller
  busy.value = action
  error.value = ''
  try {
    await work(signal)
  } catch (err) {
    if (!signal.aborted) error.value = errorText(err)
  } finally {
    if (!signal.aborted) busy.value = ''
  }
}

function requestHint() {
  return run('hint', async signal => {
    const message = props.selection
      ? `我暂选了 ${props.selection}，还没有交卷。请给我一个可以自己推导的提示。`
      : '我还没有选答案。请给我一个可以自己推导的提示。'
    const reply = await sendChat({
      mode: 'guided',
      session_messages: [{ role: 'user', content: message }],
      quiz_hint: {
        quiz_id: props.quiz.quizId, version: props.quiz.version, question_id: props.question.questionId
      }
    }, { signal })
    if (!signal.aborted) hint.value = reply.reply
  })
}

function toggleSolution() {
  if (solution.value) {
    disclosure.value = !disclosure.value
    return
  }
  return run('solution', async signal => {
    const result = await fetchQuizSolution(props.quiz, props.question.questionId, signal)
    if (signal.aborted) return
    solution.value = result
    disclosure.value = true
  })
}

function requestVariant() {
  return run('variant', async signal => {
    const paper = await generateQuizVariant(props.quiz, props.question.questionId, signal)
    if (!signal.aborted) emit('variant', paper)
  })
}
</script>

<template>
  <section v-if="!submitted || question.variantKind" class="quiz-help" aria-label="当前题的学习帮助">
    <div class="quiz-help-actions">
      <template v-if="!submitted">
        <button class="wb-secondary" type="button" :disabled="!!busy" @click="requestHint">
          <UiIcon name="chat" :size="14" />
          {{ busy === 'hint' ? '正在生成提示…' : '让 AI 给提示' }}
        </button>
        <button class="wb-link" type="button" :disabled="!!busy" :aria-expanded="disclosure" @click="toggleSolution">
          {{ disclosure ? '收起答案解析' : '查看答案解析' }}
        </button>
      </template>
      <button v-if="question.variantKind" class="wb-secondary" type="button" :disabled="!!busy" @click="requestVariant">
        <UiIcon name="spark" :size="14" />
        {{ busy === 'variant' ? '正在打开练习…' : variantLabel }}
      </button>
    </div>
    <p v-if="busy === 'variant'" class="wb-note" role="status">打开新练习后会保留当前作答。</p>
    <p v-if="error" class="wb-notice wb-warning" role="alert">{{ error }}</p>
    <div v-if="hint && !submitted" class="wb-rich quiz-help-content" aria-label="AI 提示" v-html="hintHtml"></div>
    <div v-if="disclosure && solution && !submitted" class="quiz-help-content">
      <strong>正确选项 {{ solution.answer }}</strong>
      <div class="wb-rich" v-html="solutionHtml"></div>
    </div>
  </section>
</template>

<style scoped>
.quiz-help { display: grid; gap: 8px; }
.quiz-help-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 14px; }
.quiz-help-actions .wb-secondary { gap: 6px; }
.quiz-help-content { padding: 10px 12px; border-radius: 7px; background: var(--wb-soft); }
</style>
