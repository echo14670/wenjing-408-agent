<script setup>
import { computed, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import UiIcon from '@/components/ui/UiIcon.vue'
import { generateQuiz } from '@/api/quiz'
import { errorText } from '@/api/errors'
import { attemptRoute } from '@/constants/routes'
import { useWjQuizStore } from '@/store/wjQuiz'
import { SUBJECTS } from '@/utils/subjects'
import { ATTEMPT_STATUS, DEFAULT_QUIZ_ID, DEFAULT_QUIZ_TITLE, attemptSummary } from '@/utils/quiz'

const props = defineProps({
  subjectKey: { type: String, default: 'co' },
  showVariantGuide: Boolean
})
const subject = ref(props.subjectKey)
watch(() => props.subjectKey, key => { subject.value = key })
const count = ref(3)
const pending = ref(false)
const failure = ref('')
const created = ref('')
const quizStore = useWjQuizStore()
const date = new Intl.DateTimeFormat('zh-CN', { month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit' })
const attempts = computed(() => quizStore.listAttempts())
const drafts = computed(() => attempts.value
  .filter(item => item.status === ATTEMPT_STATUS.draft)
  .map(item => ({ ...attemptSummary(item), started: Object.values(item.answers).some(Boolean) })))
const results = computed(() => attempts.value.filter(item => item.status === ATTEMPT_STATUS.submitted).slice(0, 6).map(attemptSummary))

async function generate() {
  if (pending.value) return
  pending.value = true
  failure.value = ''
  created.value = ''
  try {
    const sheet = await generateQuiz(subject.value, count.value)
    const attempt = quizStore.createAttempt({
      quizId: sheet.quizId,
      version: sheet.version,
      title: sheet.title,
      questionCount: sheet.questions.length
    })
    created.value = attempt.attemptId
  } catch (error) {
    failure.value = errorText(error)
  } finally {
    pending.value = false
  }
}
</script>

<template>
  <section class="quiz-library">
    <h1>小测练习</h1>
    <p class="wb-lead">选科目组卷，做题时随时求助，完成后回看作答。</p>
    <div v-if="showVariantGuide" class="quiz-library-guide">
      <UiIcon name="spark" :size="20" />
      <div>
        <h2>怎么练同考点变式</h2>
        <p>先打开一套小测，在任意题下点「练一道同考点变式」。做完新题可以回到原来的作答。</p>
      </div>
    </div>
    <div class="quiz-library-launch">
      <form class="quiz-library-card" @submit.prevent="generate">
        <span class="wb-set-icon wb-set-icon-real"><UiIcon name="book-open" :size="19" /></span>
        <h2>从题库组卷</h2>
        <p class="wb-note">按学科抽取已核验单选题。</p>
        <div class="quiz-library-fields">
          <div>
            <label for="quiz-builder-subject">学科</label>
            <select id="quiz-builder-subject" v-model="subject" :disabled="pending">
              <option v-for="item in SUBJECTS" :key="item.key" :value="item.key">{{ item.name }}</option>
            </select>
          </div>
          <div>
            <label for="quiz-builder-count">题数</label>
            <select id="quiz-builder-count" v-model.number="count" :disabled="pending">
              <option :value="3">3 题</option>
              <option :value="5">5 题</option>
            </select>
          </div>
        </div>
        <button class="wb-primary" type="submit" :disabled="pending">
          {{ pending ? '正在组卷…' : '生成小测' }}
        </button>
        <p v-if="failure" class="wb-notice wb-warning" role="alert">{{ failure }}</p>
      </form>
      <div class="quiz-library-card">
        <span class="wb-set-icon"><UiIcon name="quiz" :size="19" /></span>
        <span class="wb-note">示例题组 · 3 题</span>
        <h2>{{ DEFAULT_QUIZ_TITLE }}</h2>
        <p class="wb-note">练习 Cache 映射、地址划分和平均访存时间。</p>
        <RouterLink class="wb-secondary" :to="attemptRoute('', DEFAULT_QUIZ_ID)">开始固定小测</RouterLink>
      </div>
    </div>

    <section v-if="drafts.length" class="quiz-library-group" aria-labelledby="quiz-drafts-heading">
      <h2 id="quiz-drafts-heading">待完成</h2>
      <p v-if="created" class="wb-note" role="status">小测已生成。</p>
      <div class="wb-records">
        <RouterLink v-for="item in drafts" :key="item.attemptId" class="wb-record"
          :to="attemptRoute(item.attemptId, item.quizId)">
          <span>
            <strong>{{ item.title || '固定题组小测' }}</strong>
            <small>{{ item.detail }} · {{ date.format(item.updatedAt) }}</small>
          </span>
          <span class="quiz-library-action">{{ item.started ? '继续作答' : '开始作答' }}</span>
        </RouterLink>
      </div>
    </section>

    <section v-if="results.length" class="quiz-library-group" aria-labelledby="quiz-results-heading">
      <h2 id="quiz-results-heading">最近成绩</h2>
      <div class="wb-records">
        <RouterLink v-for="item in results" :key="item.attemptId" class="wb-record"
          :to="attemptRoute(item.attemptId, item.quizId)">
          <span>
            <strong>{{ item.title || '固定题组小测' }}</strong>
            <small>{{ item.detail }} · {{ date.format(item.updatedAt) }}</small>
          </span>
          <span class="quiz-library-action">查看成绩</span>
        </RouterLink>
      </div>
    </section>
  </section>
</template>

<style scoped>
.quiz-library-launch { display: grid; grid-template-columns: minmax(0, 1.35fr) minmax(0, 1fr); gap: 14px; margin-top: 18px; }
.quiz-library-card { display: grid; justify-items: start; align-content: start; gap: 9px; min-width: 0; padding: 18px; border: 1px solid var(--wb-border); border-radius: 13px; background: var(--wb-paper); }
.quiz-library-guide { display: flex; align-items: flex-start; gap: 12px; margin-top: 16px; padding: 14px; border: 1px solid var(--wb-border); border-radius: 12px; background: var(--wb-soft); color: var(--wb-ink); }
.quiz-library-guide > svg { flex: 0 0 auto; color: var(--wb-accent); }
.quiz-library-guide p { margin: 4px 0 0; color: var(--wb-muted); }
.quiz-library h1 { font-size: 28px; }
.quiz-library h2 { font-size: 16px; }
.quiz-library-fields { display: flex; flex-wrap: wrap; gap: 8px 12px; }
.quiz-library-fields > div { display: grid; gap: 4px; }
.quiz-library-fields label { color: var(--wb-muted); font-size: 13px; }
.quiz-library-fields select { min-height: 34px; max-width: 100%; padding: 4px 8px; border: 1px solid var(--wb-control-border); border-radius: 7px; background: var(--wb-paper); color: var(--wb-text); }
.quiz-library-group { margin-top: 22px; }
.quiz-library-group h2 { margin-bottom: 8px; }
.quiz-library-group p { margin-bottom: 8px; }
.quiz-library-action { flex: 0 0 auto; color: var(--wb-accent); font-size: 13px; }
@media (max-width: 620px) { .quiz-library-launch { grid-template-columns: 1fr; } }
</style>
