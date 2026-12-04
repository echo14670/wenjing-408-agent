<script setup>
import { computed, ref } from 'vue'
import UiIcon from '@/components/ui/UiIcon.vue'

const draft = defineModel({ type: String, required: true })
const intent = defineModel('intent', { type: String, required: true })
const props = defineProps({
  compact: Boolean,
  busy: Boolean,
  resumable: Boolean,
  available: { type: Boolean, default: true },
  placeholder: { type: String, required: true }
})
const emit = defineEmits(['send', 'stop', 'resume'])
const input = ref(null)
const inputLimit = computed(() => !props.compact && intent.value === 'search' ? 4000 : 6000)
const tooLong = computed(() => draft.value.trim().length > inputLimit.value)
const canSend = computed(() => !props.busy && props.available && draft.value.trim().length > 0 && !tooLong.value)

defineExpose({ focus: () => input.value?.focus() })

function send() {
  if (canSend.value) emit('send')
}

function onEnter(event) {
  if (event.isComposing || event.keyCode === 229 || event.shiftKey ||
      event.ctrlKey || event.metaKey || event.altKey) return
  event.preventDefault()
  send()
}
</script>

<template>
  <form class="wb-composer" :class="{ 'wb-composer-compact': compact }" @submit.prevent="send">
    <textarea
      ref="input"
      v-model="draft"
      aria-label="学习输入"
      :placeholder="placeholder"
      :rows="compact ? 2 : 3"
      :maxlength="inputLimit"
      :aria-invalid="tooLong || undefined"
      @keydown.enter="onEnter"
    />
    <p v-if="tooLong" class="wb-composer-limit" role="status">最多可输入 {{ inputLimit }} 字，请删减后发送。</p>
    <div class="wb-composer-bar">
      <div v-if="!compact" class="wb-intents" role="group" aria-label="输入用途">
        <button type="button" :aria-pressed="intent === 'concept'" @click="intent = 'concept'">
          <UiIcon name="chat" :size="15" /> 问知识点
        </button>
        <button type="button" :aria-pressed="intent === 'search'" @click="intent = 'search'">
          <UiIcon name="search" :size="15" /> 搜题
        </button>
      </div>
      <slot v-else name="tools" />
      <div class="wb-send-group">
        <button v-if="busy" type="button" class="wb-send wb-stop" aria-label="停止生成" @click="emit('stop')">
          <UiIcon name="stop" :size="13" /> 停止生成
        </button>
        <button v-else-if="compact && resumable && !draft.trim()" type="button" class="wb-send"
          aria-label="继续生成" @click="emit('resume')">
          继续生成 <UiIcon name="send" :size="14" />
        </button>
        <button
          v-else
          type="submit"
          class="wb-send"
          :disabled="!canSend"
          :aria-label="compact ? '发送追问' : (intent === 'concept' ? '发送问题' : '搜索题库')"
        >
          <span>{{ compact ? '发送' : (intent === 'concept' ? '提问' : '搜索') }}</span>
          <UiIcon :name="compact || intent === 'concept' ? 'send' : 'search'" :size="14" />
        </button>
      </div>
    </div>
  </form>
</template>
