<script setup>
import { nextTick, ref } from 'vue'
import { copyText } from '@/utils/clipboard'
import { downloadText } from '@/utils/storage'

const props = defineProps({
  markdown: { type: String, required: true },
  filename: { type: String, default: '问径讲解.md' }
})
const manualCopy = ref(false)
const sourceInput = ref(null)
const status = ref('')

async function copyMarkdown() {
  status.value = ''
  manualCopy.value = !(await copyText(props.markdown))
  status.value = manualCopy.value ? '请手动复制原文' : '已复制原文'
  if (manualCopy.value) {
    await nextTick()
    sourceInput.value?.focus()
    sourceInput.value?.select()
  }
}

function downloadMarkdown() {
  downloadText(props.filename, props.markdown, 'text/markdown;charset=utf-8')
}
</script>

<template>
  <div class="wb-markdown-export">
    <button type="button" class="wb-link" @click="copyMarkdown">复制原文</button>
    <button type="button" class="wb-link" @click="downloadMarkdown">下载 .md</button>
    <span class="wb-note" role="status">{{ status }}</span>
    <textarea v-if="manualCopy" ref="sourceInput" readonly rows="4"
      aria-label="讲解 Markdown 原文" :value="markdown"></textarea>
  </div>
</template>

<style scoped>
.wb-markdown-export { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 14px; margin-top: 8px; }
.wb-markdown-export button { min-height: 32px; }
.wb-markdown-export textarea {
  width: 100%;
  padding: 8px;
  border: 1px solid var(--wb-control-border);
  border-radius: 8px;
  font: inherit;
}
</style>
