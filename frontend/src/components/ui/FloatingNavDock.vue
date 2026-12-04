<script setup>
import { onBeforeUnmount, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import UiIcon from './UiIcon.vue'
import SubjectIcon from './SubjectIcon.vue'

const props = defineProps({
  active: { type: Boolean, default: false },
  page: { type: String, default: 'home' },
  inSession: { type: Boolean, default: false },
  activeSubjectKey: { type: String, default: '' },
  subjects: { type: Array, required: true },
  quizEntry: { type: [String, Object], required: true }
})

const emit = defineEmits(['expand-sidebar', 'new-question', 'open-home', 'open-page', 'open-subject'])

const revealed = ref(false)
let hideTimer = null

function clearTimer() {
  if (hideTimer !== null) {
    clearTimeout(hideTimer)
    hideTimer = null
  }
}

function showDock() {
  if (!props.active) return
  clearTimer()
  revealed.value = true
}

function scheduleHide() {
  clearTimer()
  hideTimer = window.setTimeout(() => {
    revealed.value = false
    hideTimer = null
  }, 240)
}

function hideNow() {
  clearTimer()
  revealed.value = false
}

watch(() => props.active, isActive => {
  if (!isActive) hideNow()
})

onBeforeUnmount(clearTimer)
</script>

<template>
  <div v-if="active" class="wj-dock-root" @mouseenter="showDock" @mouseleave="scheduleHide" @focusin="showDock" @focusout="scheduleHide">
    <!-- Left-edge hot zone & subtle tactile handle -->
    <div class="wj-dock-hotspot" aria-hidden="true">
      <span class="wj-dock-handle" :class="{ 'wj-dock-handle-hidden': revealed }"></span>
    </div>

    <!-- Floating vertical icon orb dock -->
    <nav
      class="wj-dock"
      :class="{ 'wj-dock-open': revealed }"
      aria-label="快捷悬浮导航"
    >
      <button type="button" class="wj-orb wj-orb-muted" data-tip="展开侧边栏" aria-label="展开侧边栏" @click="hideNow(); emit('expand-sidebar')">
        <UiIcon name="panel-left" :size="17" />
      </button>

      <button type="button" class="wj-orb wj-orb-accent" data-tip="新提问" aria-label="新提问" @click="hideNow(); emit('new-question')">
        <UiIcon name="plus" :size="18" />
      </button>

      <span class="wj-dock-sep" aria-hidden="true"></span>

      <button
        type="button"
        class="wj-orb"
        :class="{ 'wj-orb-active': page === 'home' && !activeSubjectKey && !inSession }"
        data-tip="首页"
        aria-label="首页"
        @click="hideNow(); emit('open-home')"
      >
        <UiIcon name="home" :size="17" />
      </button>

      <button
        type="button"
        class="wj-orb"
        :class="{ 'wj-orb-active': page === 'history' }"
        data-tip="学习记录"
        aria-label="学习记录"
        @click="hideNow(); emit('open-page', 'history')"
      >
        <UiIcon name="history" :size="17" />
      </button>

      <button
        type="button"
        class="wj-orb"
        :class="{ 'wj-orb-active': page === 'materials' }"
        data-tip="我的资料"
        aria-label="我的资料"
        @click="hideNow(); emit('open-page', 'materials')"
      >
        <UiIcon name="materials" :size="17" />
      </button>

      <RouterLink
        class="wj-orb"
        :to="quizEntry"
        data-tip="题单"
        aria-label="题单"
        @click="hideNow"
      >
        <UiIcon name="quiz" :size="17" />
      </RouterLink>

      <span class="wj-dock-sep" aria-hidden="true"></span>

      <button
        v-for="item in subjects"
        :key="item.key"
        type="button"
        class="wj-orb wj-orb-subject"
        :data-tone="item.key"
        :class="{ 'wj-orb-active': activeSubjectKey === item.key }"
        :data-tip="item.name"
        :aria-label="item.name"
        @click="hideNow(); emit('open-subject', item.key)"
      >
        <SubjectIcon :subject="item.key" :size="17" />
      </button>
    </nav>
  </div>
</template>

<style scoped>
.wj-dock-root {
  position: fixed;
  top: 0;
  left: 0;
  bottom: 0;
  width: 22px;
  z-index: 40;
  pointer-events: auto;
}

.wj-dock-hotspot {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: flex-start;
  padding-left: 5px;
}

.wj-dock-handle {
  width: 4px;
  height: 54px;
  border-radius: 999px;
  background: rgba(30, 58, 95, 0.22);
  transition: transform 0.22s ease, opacity 0.2s ease, background-color 0.2s ease;
}

.wj-dock-root:hover .wj-dock-handle {
  background: rgba(30, 58, 95, 0.55);
  transform: scaleY(1.15);
}

.wj-dock-handle-hidden {
  opacity: 0;
  transform: scaleY(0.7);
}

.wj-dock {
  position: fixed;
  left: 14px;
  top: 50%;
  transform: translate3d(-140%, -50%, 0) scale(0.94);
  opacity: 0;
  pointer-events: none;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 7px;
  padding: 10px 8px;
  border-radius: 999px;
  background: rgba(255, 254, 251, 0.92);
  backdrop-filter: blur(18px);
  -webkit-backdrop-filter: blur(18px);
  border: 1px solid rgba(28, 25, 23, 0.09);
  box-shadow:
    0 18px 42px rgba(18, 38, 63, 0.14),
    0 3px 10px rgba(18, 38, 63, 0.06),
    inset 0 1px 0 rgba(255, 255, 255, 0.8);
  transition:
    transform 0.3s cubic-bezier(0.22, 1, 0.36, 1),
    opacity 0.22s ease;
}

.wj-dock-open {
  transform: translate3d(0, -50%, 0) scale(1);
  opacity: 1;
  pointer-events: auto;
}

.wj-dock-sep {
  width: 20px;
  height: 1px;
  background: rgba(28, 25, 23, 0.1);
  margin: 2px 0;
}

.wj-orb {
  position: relative;
  display: inline-grid;
  place-items: center;
  width: 38px;
  height: 38px;
  border-radius: 50%;
  color: #44403C;
  background: transparent;
  border: 1px solid transparent;
  text-decoration: none;
  transition:
    transform 0.18s cubic-bezier(0.22, 1, 0.36, 1),
    background-color 0.16s ease,
    color 0.16s ease,
    box-shadow 0.16s ease;
}

.wj-orb:hover,
.wj-orb:focus-visible {
  background: #F1EFE9;
  color: #1C1917;
  transform: scale(1.08);
}

.wj-orb-muted {
  color: #78716C;
}

.wj-orb-accent {
  background: #1E3A5F;
  color: #FAF9F6;
  box-shadow: 0 3px 10px rgba(30, 58, 95, 0.26);
}

.wj-orb-accent:hover,
.wj-orb-accent:focus-visible {
  background: #142945;
  color: #FFFFFF;
}

.wj-orb-active {
  background: #E8EFF8;
  color: #1E3A5F;
  border-color: rgba(30, 58, 95, 0.22);
}

.wj-orb-subject {
  background: var(--wb-topic-bg, #F1EFE9);
  color: var(--wb-topic-ink, #1E3A5F);
}

.wj-orb-subject:hover,
.wj-orb-subject:focus-visible {
  background: var(--wb-topic-bg, #E8EFF8);
  color: var(--wb-topic-ink, #1E3A5F);
  box-shadow: 0 0 0 2px color-mix(in srgb, var(--wb-topic-ink, #1E3A5F) 28%, transparent);
}

.wj-orb-subject.wj-orb-active {
  box-shadow: 0 0 0 2px var(--wb-topic-ink, #1E3A5F);
}

/* Floating tooltip on hover */
.wj-orb::after {
  content: attr(data-tip);
  position: absolute;
  left: calc(100% + 13px);
  top: 50%;
  transform: translateY(-50%) translateX(-4px);
  padding: 5px 10px;
  border-radius: 7px;
  background: #1C1917;
  color: #FAF9F6;
  font-size: 12px;
  font-weight: 550;
  white-space: nowrap;
  pointer-events: none;
  opacity: 0;
  box-shadow: 0 6px 18px rgba(28, 25, 23, 0.2);
  transition: opacity 0.16s ease, transform 0.16s ease;
}

.wj-orb:hover::after,
.wj-orb:focus-visible::after {
  opacity: 1;
  transform: translateY(-50%) translateX(0);
}
</style>
