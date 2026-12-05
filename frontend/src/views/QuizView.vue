<script setup>
/**
 * 工作台中的小测页，按作答 ID 恢复草稿、成绩和复盘对话。
 *
 * 入口约定（与黄俊凡 / 龚巍斌对齐）：
 *   /#/quiz                        新建作答
 *   /#/quiz?quiz=co-memory-01      指定题组
 *   /#/quiz?attempt=<attempt_id>   打开原草稿或固定成绩（学习记录点这里）
 * 组件接受 attemptId 并回传 attempt-change，页面负责把 ID 写回 URL，
 * 这样刷新能续答、重做能生成新 ID，学习记录也能按同一 ID 找回。
 */
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import QuizPanel from '@/components/QuizPanel.vue'
import UiIcon from '@/components/ui/UiIcon.vue'
import { useWjQuizStore } from '@/store/wjQuiz'
import { DEFAULT_QUIZ_ID, attemptSummary } from '@/utils/quiz'
import { attemptRoute } from '@/constants/routes'

const route = useRoute()
const router = useRouter()
const quizStore = useWjQuizStore()
const attemptId = computed(() => typeof route.query.attempt === 'string' ? route.query.attempt : '')
const quizId = computed(() => typeof route.query.quiz === 'string' && route.query.quiz.trim()
  ? route.query.quiz.trim() : quizStore.getAttempt(attemptId.value)?.quizId ?? DEFAULT_QUIZ_ID)
const attempts = computed(() => quizStore.listAttempts(quizId.value)
  .filter(item => item.attemptId !== attemptId.value).slice(0, 8).map(attemptSummary))
const focusQuestion = computed(() => typeof route.query.focus === 'string' ? route.query.focus : '')
const variantOrigin = computed(() => {
  if (!quizId.value.startsWith('variant-')) return {}
  const attempt = quizStore.getAttempt(attemptId.value)
  if (attempt?.parentAttemptId) {
    return { parentAttemptId: attempt.parentAttemptId, parentQuestionId: attempt.parentQuestionId }
  }
  return {
    parentAttemptId: typeof route.query.parent === 'string' ? route.query.parent : '',
    parentQuestionId: typeof route.query.returnTo === 'string' ? route.query.returnTo : ''
  }
})

function onAttemptChange(id) {
  const query = { ...route.query, quiz: quizId.value }
  if (id) query.attempt = id
  else delete query.attempt
  if ((route.query.attempt ?? '') === (query.attempt ?? '')) return
  void router.replace({ name: 'quiz', query })
}

function openAttempt(id) {
  void router.push(attemptRoute(id, quizId.value))
}

function backToWorkbench() {
  void router.push({ name: 'workbench', query: {} })
}

function startVariant(paper, questionId) {
  const location = attemptRoute('', paper.quizId)
  if (attemptId.value) {
    location.query.parent = attemptId.value
    location.query.returnTo = questionId
  }
  void router.push(location)
}

const parentRoute = computed(() => {
  const { parentAttemptId, parentQuestionId } = variantOrigin.value
  const parent = quizStore.getAttempt(parentAttemptId)
  if (!parent || parent.attemptId === attemptId.value) return null
  const location = attemptRoute(parent.attemptId, parent.quizId)
  if (parentQuestionId) location.query.focus = parentQuestionId
  return location
})
</script>

<template>
  <QuizPanel class="quiz-page" :key="quizId + ':' + attemptId + ':' + focusQuestion" :quiz-id="quizId"
    :attempt-id="attemptId" :focus-question="focusQuestion" :variant-origin="variantOrigin"
    @attempt-change="onAttemptChange" @variant="startVariant">
    <template #navigation>
      <nav class="quiz-back" aria-label="小测导航">
        <RouterLink v-if="parentRoute" class="wb-link" :to="parentRoute">
          <UiIcon name="arrow-left" :size="13" /> 返回原题和作答
        </RouterLink>
        <RouterLink class="wb-link" :to="{ name: 'workbench', query: { view: 'quizzes' } }">
          <UiIcon name="arrow-left" :size="13" /> 返回题组
        </RouterLink>
        <button type="button" class="wb-link" @click="backToWorkbench">返回学习工作台</button>
      </nav>
    </template>
    <template #history>
      <section v-if="attempts.length" class="quiz-history">
        <h2>同题组作答记录</h2>
        <ul class="wb-records">
          <li v-for="item in attempts" :key="item.attemptId">
            <button type="button" class="wb-record" @click="openAttempt(item.attemptId)">
              <span>
                <strong>{{ item.title || '固定题组小测' }}</strong>
                <small>{{ item.status }} · {{ item.detail }}</small>
              </span>
              <span aria-hidden="true">↗</span>
            </button>
          </li>
        </ul>
      </section>
    </template>
  </QuizPanel>
</template>

<style scoped>
.quiz-page { --wb-text: var(--wb-ink); }
.quiz-back { display: flex; flex-wrap: wrap; gap: 16px; margin-bottom: 17px; }
.quiz-back .wb-link { display: inline-flex; align-items: center; gap: 5px; font-size: 13px; }
.quiz-history { margin-top: 23px; padding-top: 15px; border-top: 1px solid var(--wb-border); }
.quiz-history h2 { font-size: 15px; }
</style>
