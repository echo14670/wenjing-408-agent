<script setup>
import { RouterLink } from 'vue-router'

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
      <component :is="record.route ? RouterLink : 'button'" class="wb-record"
        v-bind="record.route ? { to: record.route } : { type: 'button', title: record.session.stem }"
        @click="record.session && emit('open-session', record.session)">
        <span>
          <strong>{{ record.title }}</strong>
          <small>{{ record.detail }}<template v-if="Number.isFinite(record.updatedAt)"> · {{ dates.format(record.updatedAt) }}</template></small>
        </span>
        <span aria-hidden="true">↗</span>
      </component>
      <button v-if="record.session" type="button" class="wb-link wb-delete"
        :aria-label="'删除记录 ' + record.session.stem" @click="emit('remove-session', record.session)">删除</button>
    </li>
  </ul>
  <p v-else class="wb-empty">{{ filtered ? '当前分类暂无学习记录。' : '暂无学习记录，可以从搜题或小测开始。' }}</p>
</template>

<style scoped>
a.wb-record { color: var(--wb-text); text-decoration: none; }
</style>
