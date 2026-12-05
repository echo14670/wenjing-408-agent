<script setup>
import { computed, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import UiIcon from '@/components/ui/UiIcon.vue'

const props = defineProps({
  records: { type: Array, required: true },
  subjectFilter: { type: String, default: '' }
})
const emit = defineEmits(['open-session', 'remove-session', 'remove-selected'])
const selecting = ref(false)
const selectedKeys = ref(new Set())
const selected = computed(() => props.records.filter(record => selectedKeys.value.has(record.key)))
const allSelected = computed(() => props.records.length > 0 && selected.value.length === props.records.length)
watch(() => props.subjectFilter, () => selectedKeys.value.clear())

function toggleSelectionMode() {
  selecting.value = !selecting.value
  selectedKeys.value.clear()
}

function toggleRecord(key) {
  if (selectedKeys.value.has(key)) selectedKeys.value.delete(key)
  else selectedKeys.value.add(key)
}

function toggleAll(checked) {
  selectedKeys.value = new Set(checked ? props.records.map(record => record.key) : [])
}

const dates = new Intl.DateTimeFormat('zh-CN', { dateStyle: 'medium', timeStyle: 'short' })
</script>

<template>
  <div v-if="records.length || selecting" class="lh-controls">
    <button type="button" class="wb-secondary" @click="toggleSelectionMode">
      {{ selecting ? '取消选择' : '选择' }}
    </button>
    <template v-if="selecting">
      <label class="lh-toggle">
        <input type="checkbox" :checked="allSelected" :disabled="!records.length"
          @change="toggleAll($event.target.checked)" />
        全选当前列表
      </label>
      <span class="wb-note" role="status">已选 {{ selected.length }} 条</span>
      <button type="button" class="wb-secondary lh-delete" :disabled="!selected.length"
        @click="emit('remove-selected', selected)">
        删除所选
      </button>
    </template>
  </div>
  <ul v-if="records.length" class="wb-records" aria-label="本机学习记录">
    <li v-for="record in records" :key="record.key" class="wb-managed-record">
      <input v-if="selecting" type="checkbox" class="lh-select-record" :id="'lh-select-' + record.key" :aria-label="'选择 ' + record.title"
        :checked="selectedKeys.has(record.key)" @change="toggleRecord(record.key)" />
      <component
        :is="selecting ? 'label' : record.route ? RouterLink : 'button'"
        class="wb-record"
        v-bind="selecting ? { for: 'lh-select-' + record.key } : record.route ? { to: record.route } : { type: 'button', title: record.session.stem }"
        @click="!selecting && record.session && emit('open-session', record.session)"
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
        <UiIcon v-if="!selecting" name="arrow-up-right" :size="15" class="lh-arrow" />
      </component>
      <button
        v-if="record.session && !selecting"
        type="button"
        class="wb-link wb-delete"
        :aria-label="'删除记录 ' + record.session.stem"
        @click="emit('remove-session', record.session)"
      >
        删除
      </button>
    </li>
  </ul>
  <p v-else class="wb-empty">{{ subjectFilter ? '当前分类暂无学习记录。' : '暂无学习记录，可以从搜题或小测开始。' }}</p>
</template>

<style scoped>
.lh-controls { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 12px; margin-bottom: 10px; }
.lh-toggle { display: inline-flex; align-items: center; gap: 5px; cursor: pointer; }
.lh-select-record, .lh-toggle input { width: 16px; height: 16px; accent-color: var(--wb-accent); cursor: pointer; }
.lh-select-record { flex: 0 0 auto; margin: 0 4px; }
.lh-delete:not(:disabled) { color: var(--c-danger, #a52828); }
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
