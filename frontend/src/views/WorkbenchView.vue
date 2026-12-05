<script setup>
import { computed, defineAsyncComponent, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import MarkdownExport from '@/components/MarkdownExport.vue'
import WorkbenchBackup from '@/components/WorkbenchBackup.vue'
import WorkbenchComposer from '@/components/WorkbenchComposer.vue'
import ModelConfigDialog from '@/components/layout/ModelConfigDialog.vue'
import QuestionShareButton from '@/components/QuestionShareButton.vue'
import LearningHistory from '@/components/LearningHistory.vue'
import QuizLibrary from '@/components/QuizLibrary.vue'
import WenjingLogo from '@/components/ui/WenjingLogo.vue'
import SubjectIcon from '@/components/ui/SubjectIcon.vue'
import UiIcon from '@/components/ui/UiIcon.vue'
import FloatingNavDock from '@/components/ui/FloatingNavDock.vue'
import CalculationVisual from '@/components/ui/CalculationVisual.vue'
import SourceTrustBar from '@/components/ui/SourceTrustBar.vue'
import { healthState, refreshHealth } from '@/api/health'
import { refreshModelProfiles, selectedModel } from '@/api/modelConfig'
import { errorText } from '@/api/errors'
import { usePracticeList } from '@/composables/usePracticeList'
import { UNCLASSIFIED_SUBJECT, useLearningHistory } from '@/composables/useLearningHistory'
import { useWjPracticeStore } from '@/store/wjPractice'
import { useWjQuizStore } from '@/store/wjQuiz'
import { useAnswerFlow } from '@/composables/useAnswerFlow'
import { useMaterialsStore } from '@/store/materials'
import { useSessionStore } from '@/store/session'
import { useWjHistoryStore } from '@/store/wjHistory'
import { HISTORY_KEY } from '@/store/history'
import { storageKey } from '@/utils/storage'
import { useWjMaterialsStore } from '@/store/wjMaterials'
import { renderRich } from '@/utils/md'
import { ATTEMPT_STATUS, DEFAULT_QUIZ_ID, quizSubjectId } from '@/utils/quiz'
import '@/styles/workbench.css'

const QuizView = defineAsyncComponent(() => import('@/views/QuizView.vue'))

const subjects = [
  { key: 'ds', name: '数据结构', mark: '数', topics: '线性表 · 树与图 · 排序查找', example: '二叉树的层序遍历是怎么做的？', search: '二叉树 层序遍历' },
  { key: 'co', name: '计算机组成原理', mark: '组', topics: '数据表示 · Cache · 指令流水', example: '什么是 Cache 组相联映射？', search: 'Cache 组相联' },
  { key: 'os', name: '操作系统', mark: '操', topics: '进程调度 · 内存分页 · 文件系统', example: '进程和线程有什么区别？', search: '进程调度' },
  { key: 'cn', name: '计算机网络', mark: '网', topics: '体系结构 · TCP 拥塞 · 路由协议', example: '为什么 TCP 建立连接要三次握手？', search: 'TCP 三次握手' }
]

const route = useRoute()
const router = useRouter()
const session = useSessionStore()
const flow = useAnswerFlow({ streamReplies: true })
const { replyDraft } = flow
const history = useWjHistoryStore()
const quizStore = useWjQuizStore()
const materials = useWjMaterialsStore()
const materialLibrary = useMaterialsStore()
const draft = ref('')
const intent = ref('concept')
const selection = ref('')
const composer = ref(null)
const thread = ref(null)
const pageScroll = ref(null)
const fileInput = ref(null)
const importText = ref('')
watch(() => materials.pendingImport?.extractedText, text => {
  importText.value = text ?? ''
}, { immediate: true })
const mobileNav = window.matchMedia('(max-width: 820px)')
const isMobileNav = ref(mobileNav.matches)
const navOpen = ref(false)
const navCollapsed = ref(false)
const showSubjects = ref(true)
const openArchives = ref({})
const expandedArchives = ref({})
const sourcesOpen = ref(false)
const showModelConfig = ref(false)
const routeNotice = ref('')
const switching = ref(false)
const chatBusy = flow.isChatting
const canContinue = flow.canContinue
const searchBusy = flow.isLoading
const similarFailure = flow.similarFailure
const practiceStore = useWjPracticeStore()
const recommendations = usePracticeList()
const { status: practiceStatus, candidates, notice: practiceNotice } = recommendations

const page = computed(() => {
  if (route.name === 'quiz') return 'quiz'
  return ['history', 'materials', 'quizzes'].includes(route.query.view) ? route.query.view : 'home'
})
const onQuizPage = computed(() => page.value === 'quiz' || page.value === 'quizzes')
watch(page, currentPage => {
  if (currentPage === 'history') history.refreshFromStorage()
})
const subject = computed(() => {
  if (route.query.subject) return subjects.find(item => item.key === route.query.subject)
  if (page.value === 'quiz') {
    const id = route.query.quiz || quizStore.getAttempt(route.query.attempt)?.quizId || DEFAULT_QUIZ_ID
    return subjects.find(item => item.key === quizSubjectId(id))
  }
  if (route.query.sid !== session.historyId) return
  const name = session.result?.workspaceSubject || session.question?.subject
  return subjects.find(item => item.name === name)
})
const quizLibraryEntry = computed(() => ({
  name: 'workbench',
  query: { view: 'quizzes', ...(subject.value && { subject: subject.value.key }) }
}))
const quizVariantEntry = computed(() => ({
  ...quizLibraryEntry.value,
  query: { ...quizLibraryEntry.value.query, guide: 'variant' }
}))
const inSession = computed(() => page.value === 'home' && session.status !== 'idle' && Boolean(session.rawInput))
const isSplitQuestionMode = computed(() => inSession.value && Boolean(question.value))
const sessionIntent = computed(() => {
  if (!session.result) return intent.value
  return session.result.workspaceIntent || 'search'
})
const recent = computed(() => history.index.filter(record => record.stem && !record.result?.fromMockFallback)
  .slice().sort((a, b) => b.updatedAt - a.updatedAt))
const historyRecords = useLearningHistory(recent, subjects)
const archiveRecords = computed(() => {
  const groups = Object.create(null)
  for (const record of historyRecords.value) {
    const group = groups[record.subjectId] ??= []
    group.push(record)
  }
  return groups
})
const historyFilter = computed(() => {
  const key = route.query.subject
  return key === UNCLASSIFIED_SUBJECT || subjects.some(item => item.key === key) ? key : ''
})
const filteredHistory = computed(() => historyFilter.value
  ? archiveRecords.value[historyFilter.value] ?? [] : historyRecords.value)
const scopedRecent = computed(() => recent.value.filter(record =>
  !subject.value || record.result?.workspaceSubject === subject.value.name || record.result?.question?.subject === subject.value.name))
const exampleSubject = computed(() => subject.value || subjects[0])
const question = computed(() => session.question)
const questionOptions = computed(() => question.value?.options ?? [])

// Subject distribution metrics for Home cards & History dashboard
const subjectStats = computed(() => {
  const total = historyRecords.value.length
  return subjects.map(s => {
    const count = archiveRecords.value[s.key]?.length ?? 0
    const share = total > 0 ? Math.round((count / total) * 100) : 0
    return {
      ...s,
      count,
      share,
      barWidth: share
    }
  })
})

const historySummary = computed(() => {
  const total = historyRecords.value.length
  const quizAttempts = quizStore.listAttempts()
  const completedQuizzes = quizAttempts.filter(a => a.status === ATTEMPT_STATUS.submitted)
  const activeSubjects = subjectStats.value.filter(s => s.count > 0).length
  return {
    total,
    completedQuizzes: completedQuizzes.length,
    activeSubjects
  }
})

let optionSelectionBefore = ''
let optionTouchStarted = null

function rememberOptionSelection(event) {
  optionSelectionBefore = window.getSelection()?.toString() ?? ''
  optionTouchStarted = event.pointerType === 'touch' ? event.timeStamp : null
}

function preserveOptionSelection(event) {
  if (event.detail === 0 || event.target instanceof HTMLInputElement) return
  if (optionTouchStarted !== null && event.timeStamp - optionTouchStarted >= 500) {
    event.preventDefault()
    return
  }
  const selected = window.getSelection()
  if (selected?.type === 'Range' && selected.toString() !== optionSelectionBefore
    && selected.getRangeAt(0).intersectsNode(event.currentTarget)) {
    event.preventDefault()
  }
}

function choiceLetter(value) {
  const letter = value?.trim().toUpperCase() ?? ''
  return /^[A-Z]$/.test(letter) && letter.charCodeAt(0) - 65 < questionOptions.value.length ? letter : ''
}

const verifiedChoice = computed(() => question.value?.reviewState === 'verified'
  ? choiceLetter(question.value.answer) : '')
const recordedChoice = computed(() => choiceLetter(session.myThought))
const citations = computed(() => Array.from(new Set(session.lastReply?.citations?.map(item => item.text) || [])))
const slices = computed(() => session.restoredFromHistory ? [] : session.contextChunks)
const activeToolResult = computed(() => {
  if (!inSession.value || session.answerCollapsed) return ''
  return session.lastReply?.toolResult || ''
})
const modelName = computed(() => {
  if (selectedModel.value) return selectedModel.value.name || selectedModel.value.model
  if (healthState.status === 'configured') return healthState.model || '模型已就绪'
  if (healthState.loading) return '连接中…'
  if (healthState.status === 'unconfigured') return '模型待配置'
  return '配置模型'
})
const pageTitle = computed(() => ({ materials: '我的资料', history: '学习记录', quizzes: '题单', quiz: '小测练习' })[page.value]
  || (inSession.value ? (sessionIntent.value === 'concept' ? '概念精讲' : '精题演练') : (subject.value?.name || '首页')))

function subjectKey(name) {
  return subjects.find(item => item.name === name)?.key
}

function queryFor(record) {
  const key = subjectKey(record.result?.workspaceSubject || record.result?.question?.subject)
  return { sid: record.id, ...(key && { subject: key }) }
}

function openHome(key) {
  navOpen.value = false
  if (page.value === 'home' && !route.query.sid && !route.query.q && !route.query.practice && subject.value?.key === key) {
    resetSession()
    return
  }
  return router.push({ name: 'workbench', query: key ? { subject: key } : {} })
}

async function newQuestion() {
  sourcesOpen.value = false
  await openHome(subject.value?.key)
  await nextTick()
  composer.value?.focus()
}

function openPage(view, key) {
  navOpen.value = false
  sourcesOpen.value = false
  return router.push({ name: 'workbench', query: { view, ...(key && { subject: key }) } })
}

function openRecord(record) {
  navOpen.value = false
  void router.push({ name: 'workbench', query: queryFor(record) })
}

function openArchiveRecord(record) {
  if (record.session) openRecord(record.session)
  else {
    navOpen.value = false
    void router.push(record.route)
  }
}

function removeRecord(record) {
  if (window.confirm('确定删除这条学习记录？') && history.remove(record.id) && session.historyId === record.id) {
    resetSession()
  }
}

function removeSelectedRecords(records) {
  if (!records.length || !window.confirm(`确定删除选中的 ${records.length} 条学习记录？此操作不可恢复。`)) return
  const sessionIds = records.filter(record => record.session).map(record => record.session.id)
  if (sessionIds.length && !history.removeSessions(sessionIds)) return
  if (sessionIds.includes(session.historyId)) resetSession()
  for (const record of records) {
    if (record.attemptId) quizStore.removeAttempt(record.attemptId)
  }
}

function removeMaterial(item) {
  if (window.confirm('确定删除「' + item.title + '」？')) materialLibrary.removeMaterial(item.material_id)
}

async function restoreRecord(record) {
  intent.value = 'search'
  await flow.load({
    q: record.stem, sessionId: record.id, mode: record.mode, scenario: 'auto',
    workspaceIntent: 'search', workspaceSubject: subject.value?.name || ''
  })
  if (session.historyId === record.id) selection.value = recordedChoice.value
}

function resetSession() {
  flow.abort()
  session.reset()
  session.rawInput = ''
  selection.value = ''
  draft.value = ''
  switching.value = false
}

watch(() => route.fullPath, (path, previousPath) => {
  if (route.name === 'quiz') {
    if (!previousPath?.startsWith('/quiz')) {
      resetSession()
      sourcesOpen.value = false
    }
    navOpen.value = false
    return
  }
  if (route.name !== 'workbench') return
  const { sid, q, mode, practice } = route.query
  if (previousPath !== undefined && page.value === 'home' && typeof sid === 'string' && session.historyId === sid && session.rawInput) return
  routeNotice.value = ''
  resetSession()
  pageScroll.value?.scrollTo(0, 0)
  if (page.value !== 'home') return

  if (typeof sid === 'string' && flow.resume(sid)) {
    selection.value = recordedChoice.value
    void nextTick(() => scrollThread(false))
    return
  }
  const record = typeof sid === 'string' ? history.getSession(sid) : null
  if (record?.stem && !record.result) {
    void restoreRecord(record)
    return
  }
  if (typeof practice === 'string' && practice) {
    const candidate = { id: practice, stem: typeof q === 'string' && q ? q : practice, requiresDetail: true }
    void openPractice(candidate, mode === 'direct' ? 'direct' : 'guided')
      .then(opened => {
        if (!opened && route.fullPath === path) routeNotice.value = '无法打开这道题，请在题库中搜索。'
      })
    return
  }
  if (typeof q === 'string' && q.trim()) {
    void fillExample(q, 'search')
  } else if (sid) {
    routeNotice.value = '这条学习记录在当前浏览器中不可用。'
  }
}, { immediate: true })

watch(() => session.historyId, id => {
  if (!id || route.name !== 'workbench' || page.value !== 'home' || route.query.sid === id) return
  const key = subject.value?.key || subjectKey(session.question?.subject)
  const target = { name: 'workbench', query: {
    sid: id, ...(key && { subject: key })
  } }
  if (route.query.q || route.query.practice) void router.replace(target)
  else void router.push(target)
})

function scrollThread(toEnd = true) {
  if (thread.value) thread.value.scrollTop = toEnd ? thread.value.scrollHeight : 0
}

watch([replyDraft, chatBusy], ([content, busy], [, wasBusy]) => {
  const element = thread.value
  if (!element || (!content && (busy || !wasBusy))) return
  if (element.scrollHeight - element.scrollTop - element.clientHeight <= 64) {
    void nextTick(() => { if (thread.value === element) scrollThread() })
  }
})

function loadQuestion(content) {
  return flow.load({
    q: content, fresh: true, scenario: 'auto',
    mode: intent.value === 'search' ? 'guided' : 'direct',
    workspaceIntent: intent.value, workspaceSubject: subject.value?.name || ''
  })
}

function retrySearch() {
  const record = history.getSession(session.historyId)
  return record?.stem && !record.result ? restoreRecord(record) : loadQuestion(session.rawInput)
}

async function askInSession(content) {
  if (question.value && session.mode === 'direct') flow.revealAnswer()
  const pending = flow.followUp(content)
  await nextTick()
  scrollThread()
  await pending
}

function stopGeneration() {
  if (!flow.stopChat()) return
  void nextTick(() => {
    scrollThread()
    composer.value?.focus()
  })
}

async function submit() {
  const content = draft.value.trim()
  if (!content || chatBusy.value || searchBusy.value || switching.value) return
  draft.value = ''
  if (inSession.value) {
    await askInSession(content)
    return
  }
  routeNotice.value = ''
  const pending = loadQuestion(content)
  await nextTick()
  pageScroll.value?.scrollTo(0, 0)
  await pending
}

async function fillExample(value, nextIntent) {
  intent.value = nextIntent
  draft.value = value
  await nextTick()
  composer.value?.focus()
}

async function searchFromConcept() {
  const query = session.rawInput
  await router.push({ name: 'workbench', query: subject.value ? { subject: subject.value.key } : {} })
  await fillExample(query, 'search')
}

function visibleReplyMarkdown(content) {
  if (sessionIntent.value !== 'concept') return content
  const explanation = content.replace(/^模型知识讲解：未命中题库，内容请结合教材核对。\s*/, '')
  return explanation || content
}

const renderedMessages = computed(() => session.visibleMessages.map(message => {
  if (message.role === 'user') return message
  const markdown = visibleReplyMarkdown(message.content)
  return { ...message, markdown, html: renderRich(markdown) }
}))
const shownMessages = computed(() => {
  if (!chatBusy.value) return renderedMessages.value
  const last = session.messages.at(-1)
  const replacing = last?.stopped ? last.id : null
  const messages = replacing ? renderedMessages.value.filter(message => message.id !== replacing) : renderedMessages.value
  if (!replyDraft.value) return messages
  return [...messages, {
    id: replacing ?? 'current-chat-draft',
    role: 'assistant',
    kind: 'final',
    html: renderRich(visibleReplyMarkdown(replyDraft.value)),
    streaming: true
  }]
})

watch(() => session.historyId, recommendations.reset)

function loadRecommendations() {
  const id = question.value.questionId
  return recommendations.load({
    questionId: id, doneQuestionIds: practiceStore.doneIds,
    excludeIds: [id, ...practiceStore.doneIds], includeUnverified: true
  })
}

async function openPractice(candidate, mode = session.mode) {
  if (!candidate.id || switching.value) return false
  switching.value = true
  try {
    const opened = await flow.startPractice(candidate, {
      mode, recordNotice: Boolean(question.value), workspaceSubject: subject.value?.name || ''
    })
    if (opened) {
      draft.value = ''
      selection.value = ''
      await nextTick()
      scrollThread(false)
    }
    return opened
  } finally {
    switching.value = false
  }
}

async function submitChoice() {
  if (!selection.value || !session.canFollowUp || switching.value) return
  session.myThought = selection.value
  await askInSession('我选择了 ' + selection.value + '。')
}

function navToggle() {
  if (isMobileNav.value) {
    navOpen.value = !navOpen.value
    if (navOpen.value) sourcesOpen.value = false
  } else {
    navCollapsed.value = !navCollapsed.value
  }
}

function toggleSources() {
  sourcesOpen.value = !sourcesOpen.value
  if (sourcesOpen.value) navOpen.value = false
}

function updateNavigation(event) {
  isMobileNav.value = event.matches
  navOpen.value = false
}

async function selectFile() {
  if (page.value !== 'materials') {
    sourcesOpen.value = false
    await router.push({ name: 'workbench', query: { view: 'materials' } })
    await nextTick()
    fileInput.value?.focus()
    return
  }
  fileInput.value?.click()
}

function importFile(event) {
  const file = event.target.files[0]
  event.target.value = ''
  if (!file) return
  void materials.importFile(file)
}

function confirmImport() {
  materials.confirmImport(importText.value)
}

function onEscape(event) {
  if (event.key !== 'Escape' || showModelConfig.value) return
  navOpen.value = false
  sourcesOpen.value = false
}

function onHistoryStorage(event) {
  if (page.value === 'history' && event.storageArea === localStorage &&
      (event.key === null || event.key === storageKey(HISTORY_KEY))) {
    history.refreshFromStorage()
  }
}

onMounted(() => {
  window.addEventListener('storage', onHistoryStorage)
  mobileNav.addEventListener('change', updateNavigation)
  document.addEventListener('keydown', onEscape)
  void refreshHealth()
  void refreshModelProfiles()
})

onBeforeUnmount(() => {
  window.removeEventListener('storage', onHistoryStorage)
  mobileNav.removeEventListener('change', updateNavigation)
  document.removeEventListener('keydown', onEscape)
  flow.abort()
})
</script>

<template>
  <div class="wb" :class="{ 'wb-sidebar-hidden': navCollapsed, 'wb-sources-hidden': !sourcesOpen }">
    <button
      v-if="navOpen || sourcesOpen"
      type="button"
      class="wb-overlay"
      :class="{ 'wb-overlay-nav': navOpen, 'wb-overlay-sources': sourcesOpen }"
      aria-label="关闭抽屉"
      @click="navOpen = false; sourcesOpen = false"
    />

    <!-- Floating hover orb dock when desktop sidebar is collapsed -->
    <FloatingNavDock
      :active="navCollapsed && !isMobileNav"
      :page="page"
      :in-session="inSession"
      :active-subject-key="subject?.key || ''"
      :subjects="subjects"
      :quiz-entry="quizLibraryEntry"
      @expand-sidebar="navCollapsed = false"
      @new-question="newQuestion"
      @open-home="openHome()"
      @open-page="openPage"
      @open-subject="openHome"
    />

    <!-- Main Left Sidebar -->
    <aside id="wb-navigation" class="wb-sidebar" :class="{ 'wb-nav-open': navOpen }" aria-label="学习导航">
      <div class="wb-sidebar-top">
        <button type="button" class="wb-brand" @click="openHome()">
          <WenjingLogo :size="36" />
          <span class="wb-brand-text">
            <strong>问径</strong>
          </span>
        </button>
      </div>

      <button type="button" class="wb-new" @click="newQuestion">
        <UiIcon name="plus" :size="16" />
        <span>新提问</span>
      </button>

      <nav class="wb-nav">
        <button
          class="wb-nav-row"
          type="button"
          :class="{ 'wb-selected': page === 'home' && !subject && !inSession }"
          :aria-current="page === 'home' && !subject && !inSession ? 'page' : undefined"
          @click="openHome()"
        >
          <UiIcon name="home" :size="16" />
          <span>首页</span>
        </button>
        <button
          class="wb-nav-row"
          type="button"
          :class="{ 'wb-selected': page === 'history' }"
          :aria-current="page === 'history' ? 'page' : undefined"
          @click="openPage('history')"
        >
          <UiIcon name="history" :size="16" />
          <span>学习记录</span>
          <span v-if="historyRecords.length" class="wb-nav-count">{{ historyRecords.length }}</span>
        </button>
        <button
          class="wb-nav-row"
          type="button"
          :class="{ 'wb-selected': page === 'materials' }"
          :aria-current="page === 'materials' ? 'page' : undefined"
          @click="openPage('materials')"
        >
          <UiIcon name="materials" :size="16" />
          <span>我的资料</span>
          <span v-if="materialLibrary.items.length" class="wb-nav-count">{{ materialLibrary.items.length }}</span>
        </button>
        <RouterLink class="wb-nav-row" :class="{ 'wb-selected': onQuizPage }"
          :aria-current="onQuizPage ? 'page' : undefined" :to="quizLibraryEntry" @click="navOpen = false">
          <UiIcon name="quiz" :size="16" />
          <span>题单</span>
        </RouterLink>
      </nav>

      <div class="wb-nav-section">
        <button type="button" class="wb-nav-heading" :aria-expanded="showSubjects" @click="showSubjects = !showSubjects">
          <span>四科专攻</span>
          <UiIcon :name="showSubjects ? 'chevron-down' : 'chevron-right'" :size="14" />
        </button>
        <div v-if="showSubjects" class="wb-nav-list">
          <div v-for="item in subjects" :key="item.key">
            <div class="wb-archive-heading">
              <button
                type="button"
                class="wb-nav-row wb-subject-nav-row"
                :class="{ 'wb-selected': subject?.key === item.key }"
                @click="openHome(item.key)"
              >
                <span class="wb-subj-chip" :data-tone="item.key">
                  <SubjectIcon :subject="item.key" :size="15" />
                </span>
                <span class="wb-nav-label">{{ item.name }}</span>
              </button>
              <button
                type="button"
                class="wb-icon-button wb-archive-toggle"
                :aria-controls="'archive-' + item.key"
                :aria-expanded="!!openArchives[item.key]"
                :aria-label="item.name + '学习记录'"
                @click="openArchives[item.key] = !openArchives[item.key]"
              >
                <UiIcon :name="openArchives[item.key] ? 'chevron-down' : 'chevron-right'" :size="13" />
              </button>
            </div>
            <div v-show="openArchives[item.key]" :id="'archive-' + item.key" class="wb-archive">
              <ul v-if="archiveRecords[item.key]?.length" :aria-label="item.name + '近期记录'">
                <li v-for="record in archiveRecords[item.key].slice(0, expandedArchives[item.key] ? 15 : 5)" :key="record.key">
                  <button type="button" class="wb-recent-row" :title="record.title" @click="openArchiveRecord(record)">
                    <span class="wb-recent-title">{{ record.title }}</span>
                    <small>{{ record.detail }}</small>
                  </button>
                </li>
              </ul>
              <p v-else class="wb-archive-empty">暂无记录</p>
              <div v-if="archiveRecords[item.key]?.length" class="wb-archive-actions">
                <button
                  v-if="archiveRecords[item.key].length > 5"
                  type="button"
                  class="wb-link"
                  @click="expandedArchives[item.key] = !expandedArchives[item.key]"
                >
                  {{ expandedArchives[item.key] ? '收起到 5 条' : '展开至 15 条' }}
                </button>
                <button type="button" class="wb-link" @click="openPage('history', item.key)">查看全部</button>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div class="wb-sidebar-footer">
        <button type="button" class="wb-config" aria-haspopup="dialog" @click="showModelConfig = true">
          <span class="wb-model-dot" :class="{ 'wb-connected': selectedModel || healthState.llmConfigured }" aria-hidden="true" />
          <span class="wb-config-label">
            <strong>模型配置</strong>
            <small :title="modelName">{{ modelName }}</small>
          </span>
          <UiIcon name="sliders" :size="14" class="wb-config-icon" />
        </button>
      </div>
    </aside>

    <ModelConfigDialog v-if="showModelConfig" workbench @close="showModelConfig = false" />

    <!-- Clean Minimal Header -->
    <header class="wb-header">
      <div class="wb-header-left">
        <button
          type="button"
          class="wb-icon-button"
          aria-label="显示或收起导航"
          aria-controls="wb-navigation"
          :title="(isMobileNav ? navOpen : !navCollapsed) ? '收起导航（移至左侧边缘可呼出快捷球）' : '展开导航'"
          :aria-expanded="isMobileNav ? navOpen : !navCollapsed"
          @click="navToggle"
        >
          <UiIcon name="panel-left" :size="17" />
        </button>

        <button
          v-if="navCollapsed && !isMobileNav"
          type="button"
          class="wb-header-brand"
          aria-label="返回首页"
          @click="openHome()"
        >
          <WenjingLogo :size="24" compact />
          <span>问径</span>
        </button>

        <div class="wb-breadcrumb">
          <span v-if="subject && (inSession || page !== 'home')" class="wb-crumb">
            <SubjectIcon :subject="subject.key" :size="14" />
            {{ subject.name }}
            <span class="wb-crumb-sep" aria-hidden="true">/</span>
          </span>
          <span class="wb-page-title">{{ pageTitle }}</span>
        </div>
      </div>

      <div class="wb-header-right">
        <button
          v-if="inSession && sessionIntent === 'concept'"
          type="button"
          class="wb-header-action"
          :disabled="chatBusy"
          @click="searchFromConcept"
        >
          <UiIcon name="search" :size="14" />
          <span>搜相关题</span>
        </button>
        <button type="button" class="wb-panel-button" :class="{ 'wb-panel-active': sourcesOpen }" :aria-expanded="sourcesOpen" @click="toggleSources">
          <UiIcon name="panel-right" :size="15" />
          <span>学习资料</span>
        </button>
      </div>
    </header>

    <!-- Main Workspace -->
    <main ref="pageScroll" class="wb-main"
      :class="{ 'wb-main-session': inSession || page === 'quiz', 'wb-main-split': isSplitQuestionMode }">
      <QuizView v-if="page === 'quiz'" />
      <QuizLibrary v-else-if="page === 'quizzes'" class="wb-lane wb-management"
        :subject-key="subject?.key" :show-variant-guide="route.query.guide === 'variant'" />
      <!-- HISTORY VIEW -->
      <section v-else-if="page === 'history'" class="wb-lane wb-management">
        <div class="wb-page-head">
          <div>
            <h1>学习记录</h1>
            <p class="wb-lead">回看答疑脉络、续答未交卷小测，掌握各科复习分布。</p>
          </div>
          <div class="wb-history-filter">
            <label for="wb-history-subject">学科</label>
            <select id="wb-history-subject" :value="historyFilter" @change="openPage('history', $event.target.value)">
              <option value="">全部学科</option>
              <option v-for="item in subjects" :key="item.key" :value="item.key">{{ item.name }}</option>
              <option :value="UNCLASSIFIED_SUBJECT">未归类</option>
            </select>
          </div>
        </div>

        <!-- Visual Study Metrics Bar -->
        <div v-if="historySummary.total > 0" class="wb-metrics-card">
          <div class="wb-metrics-grid">
            <div class="wb-metric">
              <span>累计学习</span>
              <strong>{{ historySummary.total }}</strong>
            </div>
            <div class="wb-metric">
              <span>已完成小测</span>
              <strong>{{ historySummary.completedQuizzes }}</strong>
            </div>
            <div class="wb-metric">
              <span>覆盖学科</span>
              <strong>{{ historySummary.activeSubjects }} / 4</strong>
            </div>
          </div>
          <div class="wb-dist-bar" role="img" aria-label="各学科学习分布">
            <span
              v-for="s in subjectStats.filter(item => item.count > 0)"
              :key="s.key"
              class="wb-dist-seg"
              :data-tone="s.key"
              :style="{ flex: s.count }"
              :title="`${s.name}：${s.count} 条`"
            />
          </div>
          <div class="wb-dist-legend">
            <span v-for="s in subjectStats.filter(item => item.count > 0)" :key="s.key" class="wb-dist-item" :data-tone="s.key">
              <i aria-hidden="true" />
              {{ s.name }} {{ s.count }}
            </span>
          </div>
        </div>

        <LearningHistory
          :records="filteredHistory"
          :subject-filter="historyFilter"
          @open-session="openRecord"
          @remove-session="removeRecord"
          @remove-selected="removeSelectedRecords"
        />
        <p v-if="history.persistenceError" class="wb-notice wb-warning" role="alert">{{ history.persistenceError }}</p>
        <WorkbenchBackup kind="history" />
      </section>

      <!-- MATERIALS VIEW -->
      <section v-else-if="page === 'materials'" class="wb-lane wb-management">
        <div class="wb-page-head">
          <div>
            <h1>我的资料</h1>
            <p class="wb-lead">导入笔记或讲义，答疑时自动抽取相关片段作为个人依据。</p>
          </div>
        </div>

        <div class="wb-upload">
          <span class="wb-doc-mark" aria-hidden="true"><UiIcon name="upload" :size="18" /></span>
          <div class="wb-upload-copy">
            <strong>导入学习资料</strong>
            <p>支持 TXT、Markdown 与可选中文字的 PDF</p>
          </div>
          <label class="wb-primary wb-file-button" :class="{ 'wb-disabled': materials.loading }">
            {{ materials.loading ? '正在提取…' : '选取文件' }}
            <input
              ref="fileInput"
              type="file"
              :disabled="materials.loading"
              accept=".txt,.md,.pdf"
              aria-label="选取资料文件"
              @change="importFile"
            >
          </label>
        </div>

        <p v-if="materials.loading" class="wb-notice" role="status">正在提取资料，最长等待 60 秒，请勿关闭页面…</p>

        <div v-if="materials.timeout" class="wb-notice wb-warning wb-timeout" role="alert">
          <span>资料提取超时（超过 60 秒未完成）。</span>
          <button type="button" class="wb-link" @click="materials.retryImport()">重试</button>
          <button type="button" class="wb-link" @click="materials.dismissTimeout()">知道了</button>
        </div>

        <p v-if="materials.error" class="wb-notice wb-warning" role="alert">{{ materials.error }}</p>

        <div v-if="materials.pendingImport" class="wb-import-preview">
          <h2>预览 {{ materials.pendingImport.name }}</h2>
          <p v-if="materials.pendingImport.partial" class="wb-notice wb-warning" role="status">
            部分页面提取失败，以下为已提取内容，可编辑后导入。
          </p>
          <p v-for="failure in materials.pendingImport.failures" :key="failure" class="wb-note">{{ failure }}</p>

          <fieldset class="wb-subject-pick">
            <legend class="wb-note">归类到</legend>
            <label v-for="s in subjects" :key="s.key" :class="{ 'wb-pick-active': materials.pendingImport.subject === s.key }">
              <input
                type="radio"
                name="material-subject"
                :value="s.key"
                :checked="materials.pendingImport.subject === s.key"
                @change="materials.setSubject(s.key)"
              >
              <span>{{ s.name }}</span>
            </label>
            <label :class="{ 'wb-pick-active': materials.pendingImport.subject === 'other' }">
              <input
                type="radio"
                name="material-subject"
                value="other"
                :checked="materials.pendingImport.subject === 'other'"
                @change="materials.setSubject('other')"
              >
              <span>其余资料</span>
            </label>
          </fieldset>

          <textarea v-model="importText" aria-label="提取文本预览" rows="7" />
          <div class="wb-preview-actions">
            <button type="button" class="wb-primary" :disabled="!importText.trim()" @click="confirmImport">确认导入</button>
            <button type="button" class="wb-secondary" @click="materials.cancelImport()">取消</button>
          </div>
        </div>
        <p v-else-if="materials.lastImport" class="wb-notice wb-notice-ok" role="status">
          已导入 {{ materials.lastImport.chunks }} 个片段。
        </p>

        <h2 class="wb-block-heading">已导入资料</h2>
        <ul v-if="materialLibrary.items.length" class="wb-records">
          <li v-for="item in materialLibrary.items" :key="item.material_id" class="wb-material-entry">
            <div class="wb-material-row">
              <span class="wb-mat-icon" aria-hidden="true"><UiIcon name="file-text" :size="16" /></span>
              <strong>{{ item.title }}</strong>
              <span class="wb-mat-chunks">{{ item.chunks.length }} 片段</span>
              <button type="button" class="wb-link wb-delete" :aria-label="'删除资料 ' + item.title" @click="removeMaterial(item)">删除</button>
            </div>
            <details class="wb-material-preview">
              <summary>查看正文</summary>
              <p>{{ item.extracted_text }}</p>
            </details>
          </li>
        </ul>
        <p v-else class="wb-empty">还没有导入资料。</p>
        <WorkbenchBackup kind="materials" />
      </section>

      <!-- SESSION VIEW: SPLIT-SCREEN WHEN QUESTION HIT, EDITORIAL SINGLE-COLUMN OTHERWISE -->
      <template v-else-if="inSession">
        <!-- SPLIT-SCREEN QUESTION WORKSPACE -->
        <div v-if="isSplitQuestionMode" class="wb-split">
          <!-- LEFT PANE: Pinned Question + Visual Calculation + Solution -->
          <section class="wb-split-left" aria-label="当前题目">
            <div class="wb-question wb-question-panel">
              <div class="wb-question-head">
                <div class="wb-question-meta">
                  <span v-if="subjectKey(question.subject)" class="wb-subj-chip" :data-tone="subjectKey(question.subject)">
                    <SubjectIcon :subject="subjectKey(question.subject)" :size="15" />
                  </span>
                  <span class="wb-question-subj">{{ question.subject || '计算机题库' }}</span>
                  <span class="wb-qid-tag">{{ question.questionId }}</span>
                </div>
                <div class="wb-question-badges">
                  <span class="wb-trust-seal" :class="question.reviewState === 'verified' ? 'wb-seal-ok' : 'wb-seal-pending'">
                    <UiIcon name="shield-check" :size="13" />
                    {{ question.reviewState === 'verified' ? '已核验' : '待核验' }}
                  </span>
                </div>
              </div>

              <p class="wb-stem">{{ question.stem }}</p>

              <fieldset
                v-if="questionOptions.length"
                class="wb-options"
                :disabled="session.answerRevealed || chatBusy"
                @pointerdown="rememberOptionSelection"
              >
                <legend class="wb-sr">选择一个选项</legend>
                <label
                  v-for="(option, index) in questionOptions"
                  :key="index"
                  class="wb-option-card"
                  :class="{
                    'wb-option-selected': selection === String.fromCharCode(65 + index),
                    'wb-option-correct': session.answerRevealed && verifiedChoice === String.fromCharCode(65 + index),
                    'wb-option-wrong': session.answerRevealed && recordedChoice === String.fromCharCode(65 + index) && verifiedChoice && recordedChoice !== verifiedChoice
                  }"
                  @click="preserveOptionSelection"
                >
                  <input v-model="selection" class="wb-option-radio" type="radio" name="answer" :value="String.fromCharCode(65 + index)">
                  <span class="wb-option-dot" aria-hidden="true" />
                  <span class="wb-option-text">{{ option }}</span>
                </label>
              </fieldset>

              <div v-if="!session.answerRevealed" class="wb-question-actions">
                <button
                  v-if="questionOptions.length"
                  type="button"
                  class="wb-primary"
                  :disabled="!selection || !session.canFollowUp || switching"
                  @click="submitChoice"
                >
                  {{ session.mode === 'guided' ? '提交并获取提示' : '提交并讲解' }}
                </button>
                <button type="button" class="wb-secondary" @click="flow.revealAnswer()">查看参考答案</button>
                <QuestionShareButton
                  v-if="session.isOriginal && question.questionId && !session.result?.fromMockFallback"
                  :key="question.questionId"
                  :question-id="question.questionId"
                  class="wb-share-inline"
                />
              </div>

              <!-- Graphical Deterministic Solver Diagram -->
              <CalculationVisual v-if="activeToolResult" :tool-result="activeToolResult" />

              <!-- Revealed Solution & Same-KP Practice -->
              <div v-if="session.answerRevealed" class="wb-solution">
                <div class="wb-solution-banner">
                  <div class="wb-solution-ans">
                    <span>{{ question.reviewState === 'verified' ? '参考答案' : '参考答案（待核验）' }}</span>
                    <strong>{{ question.answer || '暂未提供' }}</strong>
                  </div>
                  <span
                    v-if="session.myThought && verifiedChoice && recordedChoice"
                    class="wb-verdict"
                    :class="recordedChoice === verifiedChoice ? 'wb-verdict-ok' : 'wb-verdict-no'"
                  >
                    {{ recordedChoice === verifiedChoice ? '回答正确' : `你的选择：${recordedChoice}` }}
                  </span>
                </div>

                <template v-if="question.solution">
                  <div class="wb-rich" v-html="renderRich(question.solution)" />
                  <MarkdownExport :key="session.historyId" :markdown="question.solution" filename="题库解析.md" />
                </template>

                <div class="wb-solution-footer">
                  <button
                    type="button"
                    class="wb-primary-soft"
                    :disabled="chatBusy || switching || practiceStatus === 'loading'"
                    @click="loadRecommendations"
                  >
                    <UiIcon name="spark" :size="14" />
                    <span>{{ practiceStatus === 'loading' ? '正在查找同考点练习…' : '再练一道' }}</span>
                  </button>
                  <QuestionShareButton
                    v-if="session.isOriginal && question.questionId && !session.result?.fromMockFallback"
                    :key="question.questionId"
                    :question-id="question.questionId"
                  />
                </div>

                <p v-if="practiceNotice" class="wb-note">{{ practiceNotice }}</p>
                <p v-if="practiceStatus === 'empty'" class="wb-note">当前题暂无更多相关练习。</p>
                <p v-if="practiceStatus === 'error'" class="wb-notice wb-warning" role="alert">推荐加载失败，可以点击“再练一道”重试。</p>
                <ul v-if="practiceStatus === 'ready'" class="wb-result-list">
                  <li v-for="item in candidates" :key="item.id">
                    <button type="button" :disabled="chatBusy || switching" @click="openPractice(item)">
                      <span><small>{{ item.id }}</small>{{ item.stem }}</span>
                      <UiIcon name="arrow-up-right" :size="15" />
                    </button>
                  </li>
                </ul>
                <p v-if="switching" class="wb-note" role="status">正在加载题目详情…</p>
                <p v-if="similarFailure" class="wb-notice wb-warning" role="alert">{{ similarFailure.error.message }}</p>
              </div>
            </div>
          </section>

          <!-- RIGHT PANE: Mentor Dialogue & Mode Switcher -->
          <section class="wb-split-right" aria-label="导师讲解">
            <div class="wb-tutor-bar">
              <div class="wb-modes" role="group" aria-label="追问方式">
                <button
                  v-for="mode in ['guided', 'direct']"
                  :key="mode"
                  type="button"
                  :disabled="chatBusy || switching || !session.result"
                  :aria-pressed="session.mode === mode"
                  @click="flow.setPracticeMode(mode)"
                >
                  {{ mode === 'guided' ? '引导学习' : '直接讲解' }}
                </button>
              </div>
              <span v-if="session.mode === 'guided' && session.answerRevealed" class="wb-tutor-status">已揭示答案</span>
            </div>

            <div ref="thread" class="wb-thread wb-split-thread">
              <div class="wb-conversation wb-split-conversation">
                <div v-if="!shownMessages.length && !chatBusy && !session.chatError" class="wb-tutor-welcome">
                  <WenjingLogo :size="32" />
                  <p v-if="session.mode === 'guided'">先在左侧选出你的答案，或在下方写下当前卡住的一步，我会沿着你的思路逐步引导。</p>
                  <p v-else>点击左侧提交选项，或直接在下方追问任意推导步骤。</p>
                </div>

                <template v-for="message in shownMessages" :key="message.id">
                  <p v-if="message.role === 'user'" class="wb-user-message">{{ message.content }}</p>
                  <article
                    v-else
                    class="wb-assistant"
                    :class="{ 'wb-assistant-stopped': message.stopped }"
                    :aria-busy="message.streaming || undefined"
                  >
                    <div class="wb-assistant-heading">
                      <WenjingLogo :size="24" compact />
                      <SourceTrustBar
                        :citations="citations"
                        :question="question"
                        :has-tool-result="Boolean(activeToolResult)"
                        :is-hint="message.kind === 'hint'"
                      />
                    </div>
                    <div class="wb-rich" v-html="message.html" />
                    <MarkdownExport v-if="message.markdown?.trim()" :markdown="message.markdown" />
                    <p v-if="message.stopped" class="wb-note wb-stopped-note" role="status">已停止生成，可以继续提问。</p>
                  </article>
                </template>

                <div v-if="chatBusy && !replyDraft" class="wb-assistant wb-assistant-loading" role="status">
                  <div class="wb-assistant-heading">
                    <WenjingLogo :size="24" compact />
                    <span class="wb-thinking">正在梳理推导思路…</span>
                  </div>
                </div>
                <p v-if="session.chatStatus === 'stopped' && !shownMessages.some(m => m.stopped)" class="wb-note" role="status">
                  已停止生成，可以继续提问。
                </p>
                <div v-if="session.chatError" class="wb-notice wb-warning" role="alert">
                  {{ errorText(session.chatError) }}
                  <button type="button" class="wb-link" @click="flow.retryChat()">重试讲解</button>
                </div>
              </div>
            </div>

            <div class="wb-session-composer wb-split-composer">
              <WorkbenchComposer
                ref="composer"
                v-model="draft"
                v-model:intent="intent"
                compact
                :busy="chatBusy"
                :available="session.canFollowUp && !switching"
                :resumable="canContinue"
                placeholder="写下你的思路，或追问题目的某一步…"
                @send="submit"
                @stop="stopGeneration"
                @resume="flow.continueChat()"
              >
                <template #tools>
                  <span class="wb-composer-tag">{{ session.mode === 'guided' ? '苏格拉底引导' : '完整精讲' }}</span>
                </template>
              </WorkbenchComposer>
            </div>
          </section>
        </div>

        <!-- SINGLE-COLUMN CONCEPT / SIMILAR-QUESTIONS SESSION -->
        <template v-else>
          <div ref="thread" class="wb-thread">
            <div class="wb-lane wb-conversation">
              <p class="wb-user-message">{{ session.rawInput }}</p>
              <p v-if="searchBusy" class="wb-notice" role="status">正在检索题库…</p>
              <div v-if="session.error" class="wb-notice wb-warning" role="alert">
                {{ errorText(session.error) }}
                <button type="button" class="wb-link" @click="retrySearch">重试搜索</button>
              </div>

              <section v-if="session.similar.length" class="wb-question">
                <div class="wb-question-head">
                  <h2>找到 {{ session.similar.length }} 道相似题</h2>
                </div>
                <ul class="wb-result-list">
                  <li v-for="(item, index) in session.similar" :key="item.id || index">
                    <button
                      type="button"
                      :disabled="switching || !item.id"
                      @click="openPractice({ id: item.id, stem: item.text || item.id, requiresDetail: true })"
                    >
                      <span><small v-if="item.id">{{ item.id }}</small>{{ item.text }}</span>
                      <UiIcon name="arrow-up-right" :size="15" />
                    </button>
                  </li>
                </ul>
                <p v-if="switching" class="wb-note" role="status">正在加载题目详情…</p>
                <p v-if="similarFailure" class="wb-notice wb-warning" role="alert">{{ similarFailure.error.message }}</p>
              </section>

              <p v-else-if="session.result && sessionIntent === 'search'" class="wb-notice">
                题库中未匹配到原题，你可以补充题干条件，或在下方直接追问解题思路。
              </p>

              <!-- Graphical Solver Card for out-of-bank Cache questions -->
              <CalculationVisual v-if="activeToolResult" :tool-result="activeToolResult" />

              <template v-for="message in shownMessages" :key="message.id">
                <p v-if="message.role === 'user'" class="wb-user-message">{{ message.content }}</p>
                <article
                  v-else
                  class="wb-assistant"
                  :class="{ 'wb-assistant-stopped': message.stopped }"
                  :aria-busy="message.streaming || undefined"
                >
                  <div class="wb-assistant-heading">
                    <WenjingLogo :size="24" compact />
                    <SourceTrustBar
                      :citations="citations"
                      :question="null"
                      :has-tool-result="Boolean(activeToolResult)"
                      :is-concept="sessionIntent === 'concept'"
                      :is-hint="message.kind === 'hint'"
                    />
                  </div>
                  <div class="wb-rich" v-html="message.html" />
                  <MarkdownExport v-if="message.markdown?.trim()" :markdown="message.markdown" />
                  <p v-if="message.stopped" class="wb-note wb-stopped-note" role="status">已停止生成，可以继续提问。</p>
                </article>
              </template>

              <div v-if="chatBusy && !replyDraft" class="wb-assistant wb-assistant-loading" role="status">
                <div class="wb-assistant-heading">
                  <WenjingLogo :size="24" compact />
                  <span class="wb-thinking">正在生成精讲…</span>
                </div>
              </div>
              <p v-if="session.chatStatus === 'stopped' && !shownMessages.some(m => m.stopped)" class="wb-note" role="status">
                已停止生成，可以继续提问。
              </p>
              <div v-if="session.chatError" class="wb-notice wb-warning" role="alert">
                {{ errorText(session.chatError) }}
                <button type="button" class="wb-link" @click="flow.retryChat()">重试讲解</button>
              </div>
            </div>
          </div>

          <div class="wb-session-composer">
            <div class="wb-lane">
              <WorkbenchComposer
                ref="composer"
                v-model="draft"
                v-model:intent="intent"
                compact
                :busy="chatBusy"
                :available="session.canFollowUp && !switching"
                :resumable="canContinue"
                placeholder="继续追问…"
                @send="submit"
                @stop="stopGeneration"
                @resume="flow.continueChat()"
              >
                <template #tools>
                  <div v-if="sessionIntent === 'search'" class="wb-modes" role="group" aria-label="追问方式">
                    <button
                      v-for="mode in ['guided', 'direct']"
                      :key="mode"
                      type="button"
                      :disabled="chatBusy || switching || !session.result"
                      :aria-pressed="session.mode === mode"
                      @click="flow.setPracticeMode(mode)"
                    >
                      {{ mode === 'guided' ? '引导学习' : '直接讲解' }}
                    </button>
                  </div>
                  <span v-else class="wb-composer-tag">概念精讲</span>
                </template>
              </WorkbenchComposer>
            </div>
          </div>
        </template>
      </template>

      <!-- HOME / SUBJECT DASHBOARD VIEW -->
      <section v-else class="wb-lane wb-home">
        <div class="wb-home-intro">
          <div v-if="subject" class="wb-subject-scope">
            <button type="button" class="wb-back-pill" @click="openHome()">
              <UiIcon name="arrow-left" :size="14" />
              <span>全部学科</span>
            </button>
          </div>
          <div class="wb-hero-title-row">
            <span v-if="subject" class="wb-hero-subj-icon" :data-tone="subject.key">
              <SubjectIcon :subject="subject.key" :size="26" />
            </span>
            <h1>{{ subject ? subject.name : '探问有径，循序精研' }}</h1>
          </div>
          <p class="wb-lead">{{ subject ? subject.topics : '输入计算机知识点或题目，查讲解、找思路，也可以练习同考点变式。' }}</p>
        </div>

        <p v-if="routeNotice" class="wb-notice wb-warning" role="status">{{ routeNotice }}</p>

        <WorkbenchComposer
          ref="composer"
          v-model="draft"
          v-model:intent="intent"
          :placeholder="intent === 'concept' ? '输入想弄懂的计算机概念或原理…' : '输入题干、题库题号或考点关键词…'"
          @send="submit"
        />

        <div class="wb-suggestions">
          <button v-if="intent === 'concept'" type="button" class="wb-sug-chip" @click="fillExample(exampleSubject.example, 'concept')">
            <UiIcon name="spark" :size="13" />
            <span>{{ exampleSubject.example }}</span>
          </button>
          <button v-else type="button" class="wb-sug-chip" @click="fillExample(exampleSubject.search, 'search')">
            <UiIcon name="search" :size="13" />
            <span>{{ exampleSubject.search }}</span>
          </button>
        </div>

        <section class="wb-sets-entry" aria-label="题单入口">
          <div class="wb-section-heading">
            <h2>题单演练</h2>
          </div>
          <div class="wb-sets-grid">
            <RouterLink class="wb-set-card" :to="quizLibraryEntry">
              <span class="wb-set-icon wb-set-icon-real"><UiIcon name="book-open" :size="19" /></span>
              <div class="wb-set-copy">
                <strong>题库演练</strong>
                <p>选四门科目之一，抽取 3 或 5 道已核验题。交卷后可问 AI 复盘。</p>
              </div>
              <UiIcon name="arrow-up-right" :size="16" class="wb-set-arrow" />
            </RouterLink>
            <RouterLink class="wb-set-card wb-set-card-sim" :to="quizVariantEntry">
              <span class="wb-set-icon wb-set-icon-sim"><UiIcon name="spark" :size="19" /></span>
              <div class="wb-set-copy">
                <strong>同考点变式</strong>
                <p>从题库小测再练同一个考点。有题源时，可做程序验算变式或已核验的同考点题。</p>
              </div>
              <UiIcon name="arrow-up-right" :size="16" class="wb-set-arrow" />
            </RouterLink>
          </div>
        </section>

        <!-- 4-Subject Visual Grid -->
        <section v-if="!subject" class="wb-subjects">
          <div class="wb-section-heading">
            <h2>四科专攻</h2>
            <span v-if="healthState.questions != null" class="wb-bank-pill">题库收录 {{ healthState.questions }} 题</span>
          </div>
          <div class="wb-subject-grid">
            <button
              v-for="item in subjectStats"
              :key="item.key"
              type="button"
              class="wb-subject-card"
              :data-tone="item.key"
              @click="openHome(item.key)"
            >
              <div class="wb-subject-card-top">
                <span class="wb-subject-icon" :data-tone="item.key" aria-hidden="true">
                  <SubjectIcon :subject="item.key" :size="22" />
                </span>
                <span class="wb-subject-arrow" aria-hidden="true"><UiIcon name="arrow-up-right" :size="16" /></span>
              </div>
              <div class="wb-subject-detail">
                <strong>{{ item.name }}</strong>
                <p>{{ item.topics }}</p>
              </div>
              <div class="wb-subject-meter">
                <span class="wb-meter-track">
                  <span class="wb-meter-fill" :style="{ width: Math.max(item.barWidth, item.count ? 14 : 0) + '%' }" />
                </span>
                <span class="wb-meter-label">{{ item.count ? `${item.count} 条记录` : '开始探索' }}</span>
              </div>
            </button>
          </div>
        </section>

        <!-- Recent Sessions -->
        <section v-if="scopedRecent.length" class="wb-home-recent">
          <div class="wb-section-heading">
            <h2>继续学习</h2>
            <button class="wb-link" type="button" @click="openPage('history')">全部记录</button>
          </div>
          <ul class="wb-records">
            <li v-for="record in scopedRecent.slice(0, 3)" :key="record.id">
              <button type="button" class="wb-record" @click="openRecord(record)">
                <strong>{{ record.stem }}</strong>
                <UiIcon name="arrow-up-right" :size="15" />
              </button>
            </li>
          </ul>
        </section>
      </section>
    </main>

    <!-- Right Sources Drawer -->
    <aside v-if="sourcesOpen" class="wb-sources" aria-label="学习资料">
      <div class="wb-sources-head">
        <h2>依据与资料</h2>
        <button type="button" class="wb-icon-button" aria-label="收起学习资料" @click="sourcesOpen = false">
          <UiIcon name="close" :size="16" />
        </button>
      </div>

      <section v-if="inSession && (question || session.similar.length)" class="wb-source-section">
        <h3>题库出处</h3>
        <dl v-if="question" class="wb-source-facts">
          <div><dt>题号</dt><dd>{{ question.questionId }}</dd></div>
          <div v-if="question.chapter"><dt>章节</dt><dd>{{ question.chapter }}</dd></div>
          <div v-if="question.sourceRef"><dt>来源</dt><dd>{{ question.sourceRef }}</dd></div>
        </dl>
        <p v-else class="wb-note">找到 {{ session.similar.length }} 道相似题。</p>
      </section>

      <section class="wb-source-section">
        <h3>本轮引用</h3>
        <ul v-if="inSession && citations.length" class="wb-citations">
          <li v-for="citation in citations" :key="citation">{{ citation }}</li>
        </ul>
        <details v-if="inSession && slices.length" class="wb-slices">
          <summary>查看 {{ slices.length }} 个个人资料片段</summary>
          <p v-for="(slice, index) in slices" :key="index">{{ slice }}</p>
        </details>
        <div v-if="!inSession || (!citations.length && !slices.length)" class="wb-source-empty">
          <span class="wb-doc-mark" aria-hidden="true"><UiIcon name="file-text" :size="16" /></span>
          <strong>{{ inSession ? '本轮未引用外部资料' : '资料依据会在此展示' }}</strong>
          <button type="button" class="wb-secondary" @click="selectFile">导入资料</button>
        </div>
      </section>

      <section v-if="activeToolResult" class="wb-source-section">
        <h3>求解器核验</h3>
        <CalculationVisual :tool-result="activeToolResult" />
      </section>
    </aside>
  </div>
</template>
