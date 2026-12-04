<script setup>
defineProps({
  subject: { type: String, required: true },
  size: { type: Number, default: 18 }
})
</script>

<template>
  <!-- 数据结构：精简二叉树 -->
  <svg
    v-if="subject === 'ds'"
    class="wj-subj-svg"
    :width="size"
    :height="size"
    viewBox="0 0 24 24"
    fill="none"
    xmlns="http://www.w3.org/2000/svg"
    aria-hidden="true"
  >
    <path d="M12 7.5L7.4 12.2M12 7.5L16.6 12.2M6.2 15.2L4.6 18M8.3 15.2L9.8 18M17.6 15.2L19.2 18" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" />
    <circle cx="12" cy="5.2" r="2.4" fill="currentColor" fill-opacity="0.16" stroke="currentColor" stroke-width="1.6" />
    <circle cx="7" cy="13.4" r="2" fill="currentColor" fill-opacity="0.14" stroke="currentColor" stroke-width="1.6" />
    <circle cx="17" cy="13.4" r="2" fill="currentColor" fill-opacity="0.14" stroke="currentColor" stroke-width="1.6" />
    <circle cx="4.2" cy="19.2" r="1.5" fill="currentColor" />
    <circle cx="10" cy="19.2" r="1.5" fill="currentColor" />
    <circle cx="19.5" cy="19.2" r="1.5" fill="currentColor" />
  </svg>

  <!-- 计算机组成原理：处理器芯片与 Cache 块 -->
  <svg
    v-else-if="subject === 'co'"
    class="wj-subj-svg"
    :width="size"
    :height="size"
    viewBox="0 0 24 24"
    fill="none"
    xmlns="http://www.w3.org/2000/svg"
    aria-hidden="true"
  >
    <rect x="6" y="6" width="12" height="12" rx="2.6" fill="currentColor" fill-opacity="0.12" stroke="currentColor" stroke-width="1.65" />
    <rect x="9.5" y="9.5" width="5" height="5" rx="1" fill="currentColor" fill-opacity="0.28" stroke="currentColor" stroke-width="1.4" />
    <path d="M9.5 3V6M14.5 3V6M9.5 18V21M14.5 18V21M3 9.5H6M3 14.5H6M18 9.5H21M18 14.5H21" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" />
  </svg>

  <!-- 操作系统：内核分层与进程调度栈 -->
  <svg
    v-else-if="subject === 'os'"
    class="wj-subj-svg"
    :width="size"
    :height="size"
    viewBox="0 0 24 24"
    fill="none"
    xmlns="http://www.w3.org/2000/svg"
    aria-hidden="true"
  >
    <path d="M12 3.5L20 7.7L12 11.9L4 7.7L12 3.5Z" fill="currentColor" fill-opacity="0.18" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" />
    <path d="M4.5 12.1L12 16.1L19.5 12.1" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" />
    <path d="M4.5 16.2L12 20.2L19.5 16.2" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" />
  </svg>

  <!-- 计算机网络：节点互联拓扑图 -->
  <svg
    v-else-if="subject === 'cn'"
    class="wj-subj-svg"
    :width="size"
    :height="size"
    viewBox="0 0 24 24"
    fill="none"
    xmlns="http://www.w3.org/2000/svg"
    aria-hidden="true"
  >
    <path d="M10.4 7L6.7 10.6M13.6 7L17.3 10.6M6.8 13.7L10.3 17.1M17.2 13.7L13.7 17.1M7.6 12H16.4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
    <circle cx="12" cy="5.5" r="2.2" fill="currentColor" fill-opacity="0.16" stroke="currentColor" stroke-width="1.6" />
    <circle cx="5.4" cy="12" r="2.2" fill="currentColor" fill-opacity="0.16" stroke="currentColor" stroke-width="1.6" />
    <circle cx="18.6" cy="12" r="2.2" fill="currentColor" fill-opacity="0.16" stroke="currentColor" stroke-width="1.6" />
    <circle cx="12" cy="18.5" r="2.2" fill="currentColor" fill-opacity="0.16" stroke="currentColor" stroke-width="1.6" />
  </svg>

  <!-- 兜底：通用书签图标 -->
  <svg
    v-else
    class="wj-subj-svg"
    :width="size"
    :height="size"
    viewBox="0 0 24 24"
    fill="none"
    xmlns="http://www.w3.org/2000/svg"
    aria-hidden="true"
  >
    <path d="M6.5 4.5H17.5V20L12 16.5L6.5 20V4.5Z" fill="currentColor" fill-opacity="0.12" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" />
  </svg>
</template>

<style scoped>
.wj-subj-svg {
  display: block;
  flex: 0 0 auto;
}
</style>
