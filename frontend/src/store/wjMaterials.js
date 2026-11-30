/**
 * 工作台资料导入（β 冲刺，高一鹏）。
 *
 * 状态机：idle → extracting（loading）→ preview（pendingImport，可编辑）
 *         失败分两类：timeout（可重试）/ error；预览支持科目归类与按科引用。
 * 通过递增的 importSeq 与 AbortController 忽略过期响应，连续重试只保留一份资料。
 */
import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { useMaterialsStore } from './materials'
import { selectContextChunks, estimateTokens } from '@/utils/chunk'
import { uploadFile } from '@/api/endpoints'
import {
  OTHER_KEY,
  filterItemsBySubject,
  suggestSubject
} from '@/utils/subjects'

export const useWjMaterialsStore = defineStore('wjMaterials', () => {
  const base = useMaterialsStore()
  const loading = ref(false)
  const error = ref(null)
  const timeout = ref(false)
  const pendingImport = ref(null)
  const lastImport = ref(null)
  const currentFile = ref(null)

  let importSeq = 0
  let abortController = null

  const items = computed(() => base.items.map(m => ({
    id: m.material_id, name: m.title,
    subject: m.subject || OTHER_KEY,
    chunks: m.chunks.map(c => ({ ...c, content: c.text, tokens: estimateTokens(c.text) }))
  })))

  function addFromText(name, text, subject = OTHER_KEY) {
    if (!text.trim()) return null
    return base.addFromUpload({ title: name, file_type: 'text', extracted_text: text, subject })
  }

  async function importFile(file, scenario = 'auto') {
    // 作废上一次未完成的请求，避免两个响应竞争写状态。
    abortController?.abort()
    abortController = new AbortController()
    const mySeq = ++importSeq
    currentFile.value = file
    loading.value = true
    error.value = null
    timeout.value = false
    pendingImport.value = null
    lastImport.value = null
    try {
      const result = await uploadFile(file, { scenario, signal: abortController.signal })
      if (mySeq !== importSeq) return null // 过期响应：忽略
      if (!result.extractedText.trim()) {
        throw new Error(result.failures[0] || '未提取到可用文本，请重试或手动输入')
      }
      pendingImport.value = {
        name: file.name,
        ...result,
        // 部分页面提取失败：有可用文本但 failure_details 非空。
        partial: result.failures.length > 0,
        subject: suggestSubject(result.extractedText)
      }
      return pendingImport.value
    } catch (err) {
      if (mySeq !== importSeq) return null // 过期异常：忽略
      if (err.kind === 'canceled') return null
      if (err.kind === 'timeout' || err.code === 'parse_timeout') {
        timeout.value = true
      } else {
        error.value = err.message
      }
      return null
    } finally {
      if (mySeq === importSeq) loading.value = false
    }
  }

  /** 用同一文件重试，importSeq 机制保证旧响应被忽略。 */
  function retryImport() {
    if (!currentFile.value || loading.value) return null
    return importFile(currentFile.value)
  }

  /** 预览中手动改选科目。 */
  function setSubject(key) {
    if (pendingImport.value) {
      pendingImport.value = { ...pendingImport.value, subject: key }
    }
  }

  /** 关闭超时提示（不发起重试）。 */
  function dismissTimeout() {
    timeout.value = false
  }

  /** 取消本次导入：中止请求并清空所有中间态，不写入任何资料。 */
  function cancelImport() {
    abortController?.abort()
    abortController = null
    importSeq += 1
    loading.value = false
    error.value = null
    timeout.value = false
    pendingImport.value = null
    currentFile.value = null
  }

  function confirmImport(
    text = pendingImport.value?.extractedText ?? '',
    subject = pendingImport.value?.subject ?? OTHER_KEY
  ) {
    if (!pendingImport.value || !text.trim()) return null
    // base.addFromUpload 内含内容去重：同一文件重试成功后确认，复用同一条，不会产生两份。
    const item = base.addFromUpload({
      title: pendingImport.value.name,
      file_type: 'text',
      extracted_text: text,
      subject: subject || OTHER_KEY
    })
    lastImport.value = {
      chunks: item.chunks.length,
      failed: pendingImport.value.failures.length,
      subject: item.subject
    }
    pendingImport.value = null
    currentFile.value = null
    return item
  }

  /**
   * 按 query 选取资料片段。
   * opts.subject：限定科目，只在该科资料内选取；该科无资料时返回 []（空结果语义）。
   * opts.allowCrossSubject：为 true 时才允许回退到全部资料，默认不跨科。
   */
  function contextFor(query, opts = {}) {
    const { subject = null, allowCrossSubject = false } = opts
    const pool = items.value.flatMap(m =>
      m.chunks.map(c => ({ ...c, subject: m.subject, index: m.id + ':' + c.id }))
    )
    const scopedPool = filterItemsBySubject(pool, subject, allowCrossSubject)
    if (subject && !allowCrossSubject && scopedPool.length === 0) return []
    return selectContextChunks(scopedPool, query, { topK: 5, tokenBudget: 1200 })
      .map(c => c.content)
  }

  return {
    items, loading, error, timeout, pendingImport, lastImport,
    totalChunks: computed(() => base.totalChunks),
    load() {}, addFromText,
    importFile, retryImport, setSubject, dismissTimeout, cancelImport,
    confirmImport, contextFor,
    tokensOf: chunks => chunks.reduce((n, c) => n + estimateTokens(c), 0),
    remove: id => base.removeMaterial(id), clear: () => base.clearAll()
  }
})
