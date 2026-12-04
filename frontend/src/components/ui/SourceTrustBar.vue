<script setup>
import { computed, ref } from 'vue'
import UiIcon from './UiIcon.vue'

const props = defineProps({
  citations: { type: Array, default: () => [] },
  question: { type: Object, default: null },
  hasToolResult: { type: Boolean, default: false },
  isConcept: { type: Boolean, default: false },
  isHint: { type: Boolean, default: false }
})

const showDetails = ref(false)

const pills = computed(() => {
  const list = []
  const cits = props.citations || []
  const hasNotes = cits.some(c => c.includes('个人资料') || c.includes('笔记'))
  const hasCalc = props.hasToolResult || cits.some(c => c.includes('确定性计算'))

  if (props.question) {
    if (props.question.reviewState === 'verified') {
      list.push({ key: 'bank', label: '题库已核验', icon: 'shield-check', tone: 'verified' })
    } else {
      list.push({ key: 'bank', label: '题库待核验', icon: 'shield-check', tone: 'pending' })
    }
  }
  if (hasCalc) {
    list.push({ key: 'calc', label: '求解器校验', icon: 'cpu', tone: 'calc' })
  }
  if (hasNotes) {
    list.push({ key: 'notes', label: '引用个人笔记', icon: 'file-text', tone: 'note' })
  }
  if (!list.length) {
    list.push({
      key: 'model',
      label: props.isConcept ? '概念精讲' : '模型推理',
      icon: 'compass',
      tone: 'model'
    })
  }
  return list
})

const detailLines = computed(() => {
  const lines = []
  if (props.question?.sourceRef) lines.push(props.question.sourceRef)
  for (const item of props.citations || []) {
    if (!item || lines.includes(item)) continue
    // Filter out raw key-value calculation dump since CalculationVisual renders it graphically
    if (item.startsWith('确定性计算') && props.hasToolResult) continue
    lines.push(item)
  }
  return lines
})
</script>

<template>
  <div class="wj-trust">
    <div class="wj-trust-pills">
      <span v-for="pill in pills" :key="pill.key" class="wj-pill" :data-pill="pill.tone">
        <UiIcon :name="pill.icon" :size="12" />
        {{ pill.label }}
      </span>
      <span v-if="isHint" class="wj-pill" data-pill="hint">引导提示</span>
      <button
        v-if="detailLines.length"
        type="button"
        class="wj-trust-toggle"
        :aria-expanded="showDetails"
        @click="showDetails = !showDetails"
      >
        {{ showDetails ? '收起依据' : '出处' }}
      </button>
    </div>
    <ul v-if="showDetails && detailLines.length" class="wj-trust-details">
      <li v-for="line in detailLines" :key="line">{{ line }}</li>
    </ul>
  </div>
</template>

<style scoped>
.wj-trust {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.wj-trust-pills {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}

.wj-pill {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 600;
  line-height: 1.5;
}

.wj-pill[data-pill="verified"] {
  background: #E8F5EC;
  color: #15803D;
}

.wj-pill[data-pill="pending"] {
  background: #FEF3C7;
  color: #B45309;
}

.wj-pill[data-pill="calc"] {
  background: #E8EFF8;
  color: #1E3A5F;
}

.wj-pill[data-pill="note"] {
  background: #FDF2E4;
  color: #9A4A12;
}

.wj-pill[data-pill="model"] {
  background: #F1EFEA;
  color: #57534E;
}

.wj-pill[data-pill="hint"] {
  background: #F3EEF9;
  color: #5B21B6;
}

.wj-trust-toggle {
  padding: 2px 6px;
  border-radius: 6px;
  font-size: 11px;
  color: #78716C;
  transition: color 0.15s ease, background-color 0.15s ease;
}

.wj-trust-toggle:hover {
  color: #1E3A5F;
  background: #F1EFEA;
}

.wj-trust-details {
  margin: 0;
  padding: 8px 12px;
  list-style: none;
  border-radius: 8px;
  background: #FAF8F4;
  border: 1px solid #ECE7DF;
  font-size: 12px;
  color: #57534E;
  display: grid;
  gap: 4px;
}
</style>
