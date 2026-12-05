<script setup>
/**
 * 小测作答面板（Beta §08 · 王翔鹏）。
 *
 * 职责边界：
 *   - 出卷、判分都走真实接口，前端不算分；
 *   - 本机只存 attempt_id / 题组版本 / 所选项 / 判分结果；
 *   - 刷新续答、重做、旧成绩查看都按 attempt_id 还原；
 *   - 页面外壳与入口由黄俊凡接工作台，本组件只接受 props 并回传 attempt 变化。
 */
import AppBadge from '@/components/common/AppBadge.vue'
import QuizQuestionHelp from '@/components/QuizQuestionHelp.vue'
import QuizReviewChat from '@/components/QuizReviewChat.vue'
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { fetchQuiz, submitQuiz } from '@/api/quiz'
import { useWjQuizStore } from '@/store/wjQuiz'
import { errorText } from '@/api/errors'
import { renderRich } from '@/utils/md'
import {
  ATTEMPT_STATUS,
  optionLetters
} from '@/utils/quiz'

const props = defineProps({
  quizId: { type: String, default: 'co-memory-01' },
  /** 从学习记录或 URL 传入：打开原草稿或固定成绩 */
  attemptId: { type: String, default: '' },
  focusQuestion: { type: String, default: '' },
  variantOrigin: { type: Object, default: () => ({}) },
  /** 嵌入工作台时不需要外层大标题 */
  embedded: { type: Boolean, default: false }
})
const emit = defineEmits(['attempt-change', 'submitted', 'variant'])

const quizStore = useWjQuizStore()
const quiz = ref(null)
const activeAttemptId = ref('')
const attempt = computed(() => quizStore.getAttempt(activeAttemptId.value))
const phase = ref('loading') // loading | answering | submitting | result | error
const loadError = ref(null)
const submitError = ref(null)
const questionIndex = ref(0)
const questionHeading = ref(null)
let requestSeq = 0

const questions = computed(() => quiz.value?.questions ?? [])
const answers = computed(() => attempt.value?.answers ?? {})
const answeredCount = computed(() => questions.value.filter(q => answers.value[q.questionId]).length)
const isSubmitted = computed(() => attempt.value?.status === ATTEMPT_STATUS.submitted)
const result = computed(() => attempt.value?.result ?? null)
const scoreRate = computed(() => result.value?.total ? Math.round(result.value.score / result.value.total * 100) : 0)
const ringCircumference = 2 * Math.PI * 30
const currentQuestion = computed(() => questions.value[questionIndex.value])
const grades = computed(() => new Map((result.value?.results ?? []).map(item => [item.questionId, item])))
const currentResult = computed(() => grades.value.get(currentQuestion.value?.questionId))
const canSubmit = computed(() => phase.value === 'answering' && answeredCount.value === questions.value.length)

async function init(attemptId = props.attemptId) {
  const seq = ++requestSeq
  phase.value = 'loading'
  loadError.value = null
  submitError.value = null
  const wanted = attemptId ? quizStore.getAttempt(attemptId) : null
  // 指定 ID 不存在时不静默新建，避免学习记录点开变成另一份作答。
  if (attemptId && !wanted) {
    loadError.value = {
      message: '这条作答记录在当前浏览器中不可用',
      detail: '换一台设备或清理过浏览器数据后，本机草稿与成绩无法找回。可以重新做一套。'
    }
    phase.value = 'error'
    return
  }
  if (wanted && wanted.quizId !== props.quizId) {
    loadError.value = { message: '这条作答属于另一套题组', detail: '请从对应的题组入口打开。' }
    phase.value = 'error'
    return
  }
  if (wanted?.status === ATTEMPT_STATUS.submitted && !Array.isArray(wanted.result?.results)) {
    loadError.value = {
      message: '这条作答的成绩记录在当前浏览器中不可用',
      detail: '成绩未保存完整。可以重新做一套。'
    }
    phase.value = 'error'
    return
  }

  try {
    const loaded = await fetchQuiz(props.quizId, { version: wanted?.version })
    if (seq !== requestSeq) return
    quiz.value = loaded
    const opened = wanted ?? quizStore.createAttempt({
      quizId: loaded.quizId,
      version: loaded.version,
      title: loaded.title,
      questionCount: loaded.questions.length,
      ...props.variantOrigin
    })
    activeAttemptId.value = opened.attemptId
    quizStore.setCurrent(opened.attemptId)
    emit('attempt-change', opened.attemptId)
    phase.value = isSubmitted.value ? 'result' : 'answering'
    const firstUnanswered = questions.value.findIndex(item => !answers.value[item.questionId])
    const focused = wanted ? questions.value.findIndex(item => item.questionId === props.focusQuestion) : -1
    questionIndex.value = focused >= 0
      ? focused
      : isSubmitted.value ? firstMissedQuestion() : Math.max(0, firstUnanswered)
  } catch (err) {
    if (seq !== requestSeq) return
    loadError.value = err
    phase.value = 'error'
  }
}

function choose(questionId, letter) {
  if (phase.value !== 'answering' || !attempt.value) return
  quizStore.saveAnswer(attempt.value.attemptId, questionId, letter)
}

async function submit() {
  if (!canSubmit.value || !attempt.value || !quiz.value) return
  const seq = ++requestSeq
  const current = attempt.value
  const sheet = quiz.value
  phase.value = 'submitting'
  submitError.value = null
  try {
    const result = await submitQuiz(sheet.quizId, sheet, current.attemptId, current.answers)
    quizStore.markSubmitted(current.attemptId, result, sheet.questions)
    if (seq !== requestSeq) return
    phase.value = 'result'
    questionIndex.value = firstMissedQuestion()
    emit('submitted', { attemptId: current.attemptId, score: result.score, total: result.total })
  } catch (err) {
    if (seq !== requestSeq) return
    // 失败后保留选项，重试仍用同一个 attempt_id；后端不会记第二条答卷
    submitError.value = err
    phase.value = 'answering'
  }
}

function redo() {
  // 重做取得当前版本。原作答仍按当时的版本保留。
  void init('')
}

function openVariant(paper) {
  emit('variant', paper, currentQuestion.value.questionId)
}

function firstMissedQuestion() {
  return Math.max(0, questions.value.findIndex(item => grades.value.get(item.questionId)?.isCorrect === false))
}

function optionText(letter) {
  return currentQuestion.value?.options[letter.charCodeAt(0) - 65] || letter
}

function questionLabel(questionId, index) {
  const grade = grades.value.get(questionId)
  const label = '第 ' + (index + 1) + ' 题'
  if (grade) return label + '，' + (grade.isCorrect ? '正确' : '答错')
  return answers.value[questionId] ? label + '，已作答' : label
}

function showQuestion(index) {
  if (index < 0 || index >= questions.value.length || index === questionIndex.value) return
  questionIndex.value = index
  void nextTick(() => questionHeading.value?.focus())
}

watch(() => [props.quizId, props.attemptId], () => { void init() })
watch(isSubmitted, submitted => {
  if (submitted && phase.value === 'answering') {
    phase.value = 'result'
    questionIndex.value = firstMissedQuestion()
  }
})
onBeforeUnmount(() => { requestSeq += 1 })
init()
</script>

<template>
  <QuizReviewChat :attempt="phase === 'result' ? attempt : null" :questions="questions"
    :question-id="currentQuestion?.questionId">
    <slot name="navigation" />
    <section class="quiz" :class="{ 'quiz-embedded': embedded }">
      <header v-if="!embedded" class="quiz-head">
        <div>
          <h1>{{ quiz?.title || '小测练习' }}{{ quiz && !quiz.title.endsWith('小测') ? '小测' : '' }}</h1>
        </div>
        <AppBadge v-if="attempt && !isSubmitted" tone="blue">未交卷</AppBadge>
      </header>

      <p v-if="phase === 'loading'" class="wb-notice" role="status">正在读取题组…</p>

      <div v-else-if="phase === 'error'" class="wb-notice wb-warning" role="alert">
        {{ loadError?.message || '题组加载失败' }}
        <span v-if="loadError?.detail"> · {{ loadError.detail }}</span>
        <button type="button" class="wb-link" @click="init()">重试</button>
        <button v-if="loadError?.message?.includes('不可用')" type="button" class="wb-link" @click="emit('attempt-change', '')">开始新作答</button>
      </div>

      <template v-else-if="quiz">
        <p v-if="!quizStore.storageOk" class="wb-notice wb-warning" role="status">
          浏览器暂时无法保存记录，刷新前请保留当前作答页面。
        </p>
        <div v-if="phase === 'result' && result" class="quiz-score-card" role="status">
          <div class="quiz-score-ring" aria-hidden="true">
            <svg width="74" height="74" viewBox="0 0 74 74">
              <circle cx="37" cy="37" r="30" fill="none" stroke="var(--wb-border)" stroke-width="6" />
              <circle v-if="scoreRate > 0" cx="37" cy="37" r="30" fill="none" stroke="var(--wb-accent)"
                stroke-width="6" stroke-linecap="round" :stroke-dasharray="ringCircumference"
                :stroke-dashoffset="ringCircumference * (1 - scoreRate / 100)" transform="rotate(-90 37 37)" />
            </svg>
            <span>{{ scoreRate }}%</span>
          </div>
          <div class="quiz-score-copy">
            <p class="quiz-score">本次得分 <strong>{{ result.score }} / {{ result.total }}</strong></p>
            <p class="wb-note">可切换题号查看解析，或在下方请 AI 复盘当前题。</p>
          </div>
          <button type="button" class="wb-primary" @click="redo">重做一套</button>
        </div>

        <div class="quiz-progress">
          <span v-if="!result" role="status">已答 {{ answeredCount }} / {{ questions.length }} 题</span>
          <div class="quiz-steps" role="group" aria-label="小测题号">
            <button v-for="(item, index) in questions" :key="item.questionId" type="button"
              :class="{ 'quiz-step-done': answers[item.questionId] }"
              :aria-current="questionIndex === index ? 'step' : undefined"
              :aria-label="questionLabel(item.questionId, index)"
              @click="showQuestion(index)">
              <span class="quiz-step-num" aria-hidden="true">{{ index + 1 }}</span>
              <span>第 {{ index + 1 }} 题</span>
              <span v-if="grades.has(item.questionId)" class="quiz-step-result"
                :class="{ 'quiz-step-result-wrong': !grades.get(item.questionId).isCorrect }">
                <span aria-hidden="true">{{ grades.get(item.questionId).isCorrect ? '✓' : '×' }}</span>
                {{ grades.get(item.questionId).isCorrect ? '正确' : '答错' }}
              </span>
            </button>
          </div>
        </div>

        <article v-if="currentQuestion" :key="currentQuestion.questionId" class="wb-question quiz-question">
          <div class="wb-question-head">
            <div>
              <span class="wb-note">第 {{ questionIndex + 1 }} 题 / {{ questions.length }}</span>
              <h2 ref="questionHeading" class="wb-stem" tabindex="-1">{{ currentQuestion.stem }}</h2>
            </div>
          </div>
          <fieldset v-if="!currentResult" class="wb-options" :disabled="phase !== 'answering'">
            <legend class="wb-sr">为第 {{ questionIndex + 1 }} 题选择一个选项</legend>
            <label v-for="letter in optionLetters(currentQuestion.options)" :key="letter"
              :class="{ 'wb-option-selected': answers[currentQuestion.questionId] === letter }">
              <input type="radio"
                :name="'quiz-' + attempt?.attemptId + '-' + currentQuestion.questionId"
                :value="letter" :checked="answers[currentQuestion.questionId] === letter"
                @change="choose(currentQuestion.questionId, letter)">
              <span>{{ currentQuestion.options[letter.charCodeAt(0) - 65] }}</span>
            </label>
          </fieldset>
          <template v-if="currentResult">
            <div class="quiz-review-options">
              <div v-if="!currentResult.isCorrect" class="quiz-review-option quiz-review-wrong">
                <span>你的选择</span><strong>{{ optionText(currentResult.selected) || '未作答' }}</strong>
              </div>
              <div class="quiz-review-option quiz-review-correct">
                <span>{{ currentResult.isCorrect ? '你的选择 · 正确' : '正确答案' }}</span>
                <strong>{{ optionText(currentResult.correct) }}</strong>
              </div>
            </div>
            <div v-if="currentResult.solution" class="wb-rich quiz-explanation" v-html="renderRich(currentResult.solution)"></div>
            <details v-if="currentQuestion.options.length" class="quiz-full-options">
              <summary>查看全部选项</summary>
              <ul><li v-for="option in currentQuestion.options" :key="option">{{ option }}</li></ul>
            </details>
          </template>
          <p v-if="currentQuestion.sourceRef" class="quiz-source">来源 · {{ currentQuestion.sourceRef }}</p>
          <QuizQuestionHelp v-if="phase === 'answering' || phase === 'result'" :quiz="quiz"
            :question="currentQuestion" :selection="answers[currentQuestion.questionId]"
            :submitted="isSubmitted" @variant="openVariant" />
        </article>

        <div v-if="submitError" class="wb-notice wb-warning" role="alert">
          交卷失败：{{ errorText(submitError) }} · 选项已保留，可重试。
        </div>

        <div v-if="phase === 'answering' || phase === 'submitting'" class="quiz-actions">
          <div class="quiz-pagination">
            <button type="button" class="wb-secondary" :disabled="questionIndex === 0" @click="showQuestion(questionIndex - 1)">上一题</button>
            <button type="button" class="wb-secondary" :disabled="questionIndex === questions.length - 1" @click="showQuestion(questionIndex + 1)">下一题</button>
          </div>
          <button type="button" class="wb-primary" :disabled="!canSubmit" @click="submit">
            {{ phase === 'submitting' ? '正在交卷…' : '交卷' }}
          </button>
          <span v-if="!canSubmit" class="quiz-tip">选完全部题目后交卷</span>
        </div>
      </template>
    </section>
    <slot name="history" />
  </QuizReviewChat>
</template>

<style scoped>
.quiz { max-width: 860px; }
.quiz-head { display: flex; align-items: flex-start; flex-wrap: wrap; justify-content: space-between; gap: 12px; margin-bottom: 16px; }
.quiz-head h1 { margin: 4px 0 0; font-size: 25px; }
.quiz-score-card {
  display: flex; align-items: center; flex-wrap: wrap; gap: 10px 14px; margin-bottom: 16px;
  padding: 12px 16px; border: 1px solid var(--wb-border); border-radius: 12px; background: var(--wb-paper);
}
.quiz-score-ring {
  display: grid; flex: 0 0 auto; place-items: center; font-size: 13px; font-weight: 700; color: var(--wb-accent);
}
.quiz-score-ring > * { grid-area: 1 / 1; }
.quiz-score-copy { flex: 1 1 170px; }
.quiz-progress { display: flex; align-items: center; flex-wrap: wrap; gap: 10px 18px; margin-bottom: 12px; font-size: 13px; color: var(--wb-muted); }
.quiz-steps, .quiz-pagination { display: flex; flex-wrap: wrap; gap: 8px; }
.quiz-steps button {
  display: inline-flex; align-items: center; gap: 9px; min-height: 38px; padding: 5px 12px;
  border: 1px solid var(--wb-border); border-radius: 8px; background: var(--wb-paper); color: var(--wb-ink);
}
.quiz-steps .quiz-step-done { background: var(--wb-soft); }
.quiz-steps button[aria-current="step"] { border-color: var(--wb-accent); background: var(--wb-active); font-weight: 650; }
.quiz-step-num {
  display: grid; place-items: center; width: 20px; height: 20px; border-radius: 50%;
  background: var(--wb-soft); color: var(--wb-accent); font-size: 11px; font-weight: 700;
}
.quiz-step-result { color: #386948; font-size: 12px; }
.quiz-step-result-wrong { color: #8a482a; }
.quiz-question .wb-question-head h2 { margin: 4px 0 0; font-size: 17px; font-weight: 600; line-height: 1.6; }
.quiz-question .wb-question-head h2:focus { outline: none; }
.quiz-source { margin: 0; font-size: 12px; color: var(--wb-muted); overflow-wrap: anywhere; }
.quiz-actions { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin-top: 16px; }
.quiz-pagination { margin-right: auto; }
.quiz-tip { flex-basis: 100%; text-align: right; font-size: 12px; color: var(--wb-muted); }
.quiz-score { margin-top: 5px; font-size: 14px; color: var(--wb-muted); }
.quiz-review-options { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 210px), 1fr)); gap: 8px; }
.quiz-review-option { display: grid; gap: 2px; padding: 8px 11px; border-radius: 7px; }
.quiz-review-option span { font-size: 12px; }
.quiz-review-wrong { background: #fbefea; color: #743720; }
.quiz-review-correct { background: #edf5ef; color: #2c5d3d; }
.quiz-explanation { margin-top: 12px; }
.quiz-full-options { margin: 9px 0; font-size: 13px; color: var(--wb-muted); }
.quiz-full-options ul { margin: 5px 0; padding-inline-start: 21px; }
.quiz-score strong { font-size: 22px; color: var(--wb-accent); }
</style>
