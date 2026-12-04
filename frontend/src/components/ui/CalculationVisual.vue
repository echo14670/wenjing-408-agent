<script setup>
import { computed } from 'vue'
import UiIcon from './UiIcon.vue'

const props = defineProps({
  toolResult: { type: String, default: '' }
})

const LABELS = {
  cache_lines: 'Cache 行数',
  sets: '组数',
  associativity: '相联路数',
  group_bits: '组索引位',
  index_bits: '块号位',
  block_offset_bits: '块内偏移',
  tag_bits: '标记位 Tag',
  accesses: '访存次数',
  hits: '命中次数',
  misses: '缺失次数',
  hit_rate: '命中率',
  average_access_time_cycles: '平均访存时间',
  average_access_time_ns: '平均访存时间',
  hit_time_cycles: 'Cache 命中耗时',
  hit_time_ns: 'Cache 命中耗时',
  miss_rate: '缺失率',
  miss_penalty_cycles: '缺失代价',
  miss_penalty_ns: '缺失代价',
  model: '访存模型'
}

const parsed = computed(() => {
  const raw = (props.toolResult || '').trim()
  if (!raw) return null
  const map = {}
  for (const part of raw.split(';')) {
    const idx = part.indexOf(':')
    if (idx <= 0) continue
    const key = part.slice(0, idx).trim()
    const val = part.slice(idx + 1).trim()
    if (key && val) map[key] = val
  }
  return Object.keys(map).length ? map : null
})

const addressDiagram = computed(() => {
  const m = parsed.value
  if (!m) return null
  const offset = Number(m.block_offset_bits)
  const middle = m.group_bits != null ? Number(m.group_bits) : (m.index_bits != null ? Number(m.index_bits) : NaN)
  const tag = m.tag_bits != null ? Number(m.tag_bits) : NaN
  if (!Number.isFinite(offset) || !Number.isFinite(middle)) return null

  const middleLabel = m.group_bits != null ? '组索引 Index' : '块号 Index'
  const segments = []
  let total = offset + middle
  if (Number.isFinite(tag) && tag > 0) {
    total += tag
    segments.push({
      key: 'tag',
      label: '标记 Tag',
      bits: tag,
      range: `${total - 1} ~ ${offset + middle}`,
      tone: 'tag'
    })
  }
  segments.push({
    key: 'index',
    label: middleLabel,
    bits: middle,
    range: `${offset + middle - 1} ~ ${offset}`,
    tone: 'index'
  })
  segments.push({
    key: 'offset',
    label: '块内偏移 Offset',
    bits: offset,
    range: `${offset - 1} ~ 0`,
    tone: 'offset'
  })

  const stats = []
  if (Number.isFinite(tag)) stats.push({ label: '地址总位宽', value: `${total} bit` })
  if (m.cache_lines) stats.push({ label: 'Cache 总行数', value: `${m.cache_lines} 行` })
  if (m.sets && m.associativity) stats.push({ label: '分组结构', value: `${m.sets} 组 × ${m.associativity} 路` })
  else if (m.index_bits != null) stats.push({ label: '映射方式', value: '直接映射' })

  let sequence = null
  if (m.accesses && m.hits != null && m.misses != null) {
    const hits = Number(m.hits)
    const misses = Number(m.misses)
    const accesses = Number(m.accesses)
    const pct = accesses > 0 ? Math.round((hits / accesses) * 100) : 0
    sequence = { accesses, hits, misses, pct }
  }

  return {
    title: m.associativity ? `${m.associativity} 路组相联地址划分` : '直接映射地址划分',
    total,
    segments: segments.map(seg => ({
      ...seg,
      // Give every segment a legible minimum flex width while preserving bit proportionality
      flex: Math.max(seg.bits, total * 0.16)
    })),
    stats,
    sequence
  }
})

const amatDiagram = computed(() => {
  const m = parsed.value
  if (!m) return null
  const isCycles = m.average_access_time_cycles != null
  const isNs = m.average_access_time_ns != null
  if (!isCycles && !isNs) return null
  const unit = isCycles ? '周期' : 'ns'
  const total = Number(isCycles ? m.average_access_time_cycles : m.average_access_time_ns)
  const hitRate = Number(m.hit_rate ?? 0)
  const missRate = Number(m.miss_rate ?? 0)
  const hitTime = Number(isCycles ? m.hit_time_cycles : m.hit_time_ns)
  const penalty = Number(isCycles ? m.miss_penalty_cycles : m.miss_penalty_ns)
  const serial = m.model === 'serial'
  const hitPart = serial ? hitTime : hitRate * hitTime
  const missPart = missRate * penalty
  const sum = hitPart + missPart || 1
  const hitPct = Math.max(12, Math.min(88, Math.round((hitPart / sum) * 100)))
  return {
    total: m[isCycles ? 'average_access_time_cycles' : 'average_access_time_ns'],
    unit,
    modelLabel: serial ? '串行访问（先查 Cache）' : '并行访问',
    hitRatePct: Math.round(hitRate * 10000) / 100,
    missRatePct: Math.round(missRate * 10000) / 100,
    hitPart: Number(hitPart.toFixed(2)),
    missPart: Number(missPart.toFixed(2)),
    hitPct,
    missPct: 100 - hitPct,
    formula: serial
      ? `${hitTime} + ${missRate} × ${penalty} = ${total} ${unit}`
      : `${hitRate} × ${hitTime} + ${missRate} × ${penalty} = ${total} ${unit}`
  }
})

const fallbackEntries = computed(() => {
  if (!parsed.value || addressDiagram.value || amatDiagram.value) return []
  return Object.entries(parsed.value).map(([k, v]) => ({
    label: LABELS[k] || k,
    value: v
  }))
})
</script>

<template>
  <section v-if="parsed" class="wj-calc" aria-label="确定性求解器可视化校验">
    <div class="wj-calc-head">
      <div class="wj-calc-title">
        <span class="wj-calc-badge"><UiIcon name="cpu" :size="14" /></span>
        <strong>{{ addressDiagram?.title || (amatDiagram ? '平均访存时间拆解' : '确定性计算核验') }}</strong>
      </div>
      <span class="wj-calc-verified">
        <UiIcon name="check" :size="12" /> 求解器已核验
      </span>
    </div>

    <!-- Cache Address Bit-Field Diagram -->
    <template v-if="addressDiagram">
      <div class="wj-bitbar" role="img" :aria-label="addressDiagram.segments.map(s => `${s.label}${s.bits}位`).join('，')">
        <div
          v-for="seg in addressDiagram.segments"
          :key="seg.key"
          class="wj-bitbar-seg"
          :data-seg="seg.tone"
          :style="{ flex: seg.flex }"
        >
          <span class="wj-bitbar-name">{{ seg.label }}</span>
          <strong class="wj-bitbar-val">{{ seg.bits }} 位</strong>
          <span class="wj-bitbar-range">bit {{ seg.range }}</span>
        </div>
      </div>

      <div class="wj-calc-stats">
        <div v-for="stat in addressDiagram.stats" :key="stat.label" class="wj-calc-stat">
          <span>{{ stat.label }}</span>
          <strong>{{ stat.value }}</strong>
        </div>
      </div>

      <div v-if="addressDiagram.sequence" class="wj-seq">
        <div class="wj-seq-head">
          <span>地址序列模拟</span>
          <strong>命中率 {{ addressDiagram.sequence.pct }}%（{{ addressDiagram.sequence.hits }}/{{ addressDiagram.sequence.accesses }}）</strong>
        </div>
        <div class="wj-seq-track">
          <span class="wj-seq-hit" :style="{ width: addressDiagram.sequence.pct + '%' }"></span>
        </div>
      </div>
    </template>

    <!-- AMAT Visual Breakdown -->
    <template v-else-if="amatDiagram">
      <div class="wj-amat-top">
        <div class="wj-amat-result">
          <strong>{{ amatDiagram.total }}</strong>
          <span>{{ amatDiagram.unit }}</span>
        </div>
        <span class="wj-amat-model">{{ amatDiagram.modelLabel }}</span>
      </div>
      <div class="wj-amat-bar">
        <div class="wj-amat-seg wj-amat-hit" :style="{ width: amatDiagram.hitPct + '%' }">
          命中 {{ amatDiagram.hitPart }}
        </div>
        <div class="wj-amat-seg wj-amat-miss" :style="{ width: amatDiagram.missPct + '%' }">
          缺失惩罚 {{ amatDiagram.missPart }}
        </div>
      </div>
      <p class="wj-amat-formula">
        <code>{{ amatDiagram.formula }}</code>
      </p>
    </template>

    <!-- Fallback structured chips -->
    <div v-else-if="fallbackEntries.length" class="wj-calc-stats">
      <div v-for="entry in fallbackEntries" :key="entry.label" class="wj-calc-stat">
        <span>{{ entry.label }}</span>
        <strong>{{ entry.value }}</strong>
      </div>
    </div>
  </section>
</template>

<style scoped>
.wj-calc {
  margin-top: 14px;
  padding: 14px 16px;
  border-radius: 12px;
  background: #FAF8F4;
  border: 1px solid #E7E2D8;
}

.wj-calc-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 12px;
}

.wj-calc-title {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  color: #1C1917;
}

.wj-calc-badge {
  display: inline-grid;
  place-items: center;
  width: 24px;
  height: 24px;
  border-radius: 7px;
  background: #E8EFF8;
  color: #1E3A5F;
}

.wj-calc-verified {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 2px 8px;
  border-radius: 999px;
  background: #E8F5EC;
  color: #15803D;
  font-size: 11px;
  font-weight: 600;
}

.wj-bitbar {
  display: flex;
  gap: 4px;
  width: 100%;
  margin-bottom: 12px;
}

.wj-bitbar-seg {
  min-width: 0;
  padding: 10px 10px 8px;
  border-radius: 9px;
  display: flex;
  flex-direction: column;
  gap: 2px;
  color: #FFFFFF;
}

.wj-bitbar-seg[data-seg="tag"] {
  background: linear-gradient(135deg, #1E3A5F, #2B5284);
}

.wj-bitbar-seg[data-seg="index"] {
  background: linear-gradient(135deg, #B45309, #D97706);
}

.wj-bitbar-seg[data-seg="offset"] {
  background: linear-gradient(135deg, #0F766E, #14968B);
}

.wj-bitbar-name {
  font-size: 11px;
  opacity: 0.88;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.wj-bitbar-val {
  font-size: 15px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  line-height: 1.25;
}

.wj-bitbar-range {
  font-family: ui-monospace, Consolas, monospace;
  font-size: 10px;
  opacity: 0.78;
}

.wj-calc-stats {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(112px, 1fr));
  gap: 8px;
}

.wj-calc-stat {
  padding: 8px 10px;
  border-radius: 8px;
  background: #FFFFFF;
  border: 1px solid #ECE7DF;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.wj-calc-stat span {
  font-size: 11px;
  color: #78716C;
}

.wj-calc-stat strong {
  font-size: 13px;
  color: #1C1917;
  font-variant-numeric: tabular-nums;
}

.wj-seq {
  margin-top: 10px;
  padding-top: 10px;
  border-top: 1px dashed #E5DFD5;
}

.wj-seq-head {
  display: flex;
  justify-content: space-between;
  font-size: 12px;
  color: #57534E;
  margin-bottom: 6px;
}

.wj-seq-head strong {
  color: #15803D;
}

.wj-seq-track {
  height: 8px;
  border-radius: 999px;
  background: #EFECE6;
  overflow: hidden;
}

.wj-seq-hit {
  display: block;
  height: 100%;
  border-radius: 999px;
  background: linear-gradient(90deg, #15803D, #22C55E);
}

.wj-amat-top {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 10px;
}

.wj-amat-result strong {
  font-size: 24px;
  color: #1E3A5F;
  font-variant-numeric: tabular-nums;
}

.wj-amat-result span {
  margin-left: 4px;
  font-size: 13px;
  color: #57534E;
}

.wj-amat-model {
  font-size: 12px;
  color: #78716C;
}

.wj-amat-bar {
  display: flex;
  height: 30px;
  border-radius: 8px;
  overflow: hidden;
  gap: 3px;
  margin-bottom: 8px;
}

.wj-amat-seg {
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 11px;
  font-weight: 600;
  color: #FFFFFF;
  white-space: nowrap;
  padding: 0 8px;
}

.wj-amat-hit {
  background: #0F766E;
}

.wj-amat-miss {
  background: #B45309;
}

.wj-amat-formula {
  margin: 0;
  font-size: 12px;
  color: #57534E;
}

.wj-amat-formula code {
  font-family: ui-monospace, Consolas, monospace;
  background: #FFFFFF;
  padding: 3px 8px;
  border-radius: 6px;
  border: 1px solid #ECE7DF;
}
</style>
