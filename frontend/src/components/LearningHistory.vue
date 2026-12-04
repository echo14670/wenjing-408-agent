<script setup>
import { RouterLink } from 'vue-router'
import UiIcon from '@/components/ui/UiIcon.vue'

defineProps({
  records: { type: Array, required: true },
  filtered: { type: Boolean, default: false }
})
const emit = defineEmits(['open-session', 'remove-session'])
const dates = new Intl.DateTimeFormat('zh-CN', { dateStyle: 'medium', timeStyle: 'short' })
</script>

<template>
  <ul v-if="records.length" class="wb-records" aria-label="本机学习记录">
    <li v-for="record in records" :key="record.key" class="wb-managed-record">
      <component
        :is="record.route ? RouterLink : 'button'"
        class="wb-record"
        v-bind="record.route ? { to: record.route } : { type: 'button', title: record.session.stem }"
        @click="record.session && emit('open-session', record.session)"
      >
        <span class="lh-body">
          <span class="lh-icon" :class="record.route ? 'lh-icon-quiz' : 'lh-icon-chat'" aria-hidden="true">
            <UiIcon :name="record.route ? 'quiz' : 'book-open'" :size="15" />
          </span>
          <span class="lh-copy">
            <strong>{{ record.title }}</strong>
            <small>{{ record.detail }}<template v-if="Number.isFinite(record.updatedAt)"> · {{ dates.format(record.updatedAt) }}</template></small>
          </span>
        </span>
        <UiIcon name="arrow-up-right" :size="15" class="lh-arrow" />
      </component>
      <button
        v-if="record.session"
        type="button"
        class="wb-link wb-delete"
        :aria-label="'删除记录 ' + record.session.stem"
        @click="emit('remove-session', record.session)"
      >
        删除
      </button>
    </li>
  </ul>
  <p v-else class="wb-empty">{{ filtered ? '当前分类暂无学习记录。' : '暂无学习记录，可以从搜题或小测开始。' }}</p>
</template>

<style scoped>
a.wb-record { color: var(--wb-text); text-decoration: none; }
.lh-body {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
  flex: 1;
}
.lh-icon {
  display: inline-grid;
  place-items: center;
  width: 34px;
  height: 34px;
  flex: 0 0 auto;
  border-radius: 9px;
}
.lh-icon-chat { background: #E8EFF8; color: #1E3A5F; }
.lh-icon-quiz { background: #F8EFE0; color: #A15C07; }
.lh-copy { min-width: 0; }
.lh-arrow { color: var(--wb-faint); flex: 0 0 auto; }
</style>
