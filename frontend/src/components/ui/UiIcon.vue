<script setup>
defineProps({
  name: { type: String, required: true },
  size: { type: Number, default: 16 }
})
</script>

<template>
  <svg
    class="wj-icon"
    :width="size"
    :height="size"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    stroke-width="1.75"
    stroke-linecap="round"
    stroke-linejoin="round"
    aria-hidden="true"
  >
    <template v-if="name === 'home'">
      <path d="M3 10.5L12 3.5L21 10.5" />
      <path d="M5.5 9.5V19.5C5.5 20.05 5.95 20.5 6.5 20.5H17.5C18.05 20.5 18.5 20.05 18.5 19.5V9.5" />
      <path d="M9.5 20.5V14.5H14.5V20.5" />
    </template>
    <template v-else-if="name === 'history'">
      <circle cx="12" cy="12" r="8.5" />
      <path d="M12 7.5V12L15 14" />
    </template>
    <template v-else-if="name === 'materials'">
      <path d="M4 6.5C4 5.4 4.9 4.5 6 4.5H9.8L11.6 6.8H18C19.1 6.8 20 7.7 20 8.8V17.5C20 18.6 19.1 19.5 18 19.5H6C4.9 19.5 4 18.6 4 17.5V6.5Z" />
    </template>
    <template v-else-if="name === 'quiz'">
      <rect x="4.5" y="4" width="15" height="16.5" rx="2.5" />
      <path d="M9 4V2.8C9 2.36 9.36 2 9.8 2H14.2C14.64 2 15 2.36 15 2.8V4" />
      <path d="M8.5 11.2L10.8 13.5L15.6 8.7" />
      <path d="M8.5 16.5H15.5" />
    </template>
    <template v-else-if="name === 'plus'">
      <path d="M12 5V19M5 12H19" />
    </template>
    <template v-else-if="name === 'search'">
      <circle cx="11" cy="11" r="6.8" />
      <path d="M16.2 16.2L20.5 20.5" />
    </template>
    <template v-else-if="name === 'chat'">
      <path d="M4.5 6.5C4.5 5.4 5.4 4.5 6.5 4.5H17.5C18.6 4.5 19.5 5.4 19.5 6.5V14.5C19.5 15.6 18.6 16.5 17.5 16.5H9.8L5.5 20V16.5H6.5C5.4 16.5 4.5 15.6 4.5 14.5V6.5Z" />
      <path d="M8.5 9.5H15.5M8.5 12.8H13" />
    </template>
    <template v-else-if="name === 'panel-left'">
      <rect x="3.5" y="4.5" width="17" height="15" rx="2.5" />
      <path d="M9.5 4.5V19.5" />
    </template>
    <template v-else-if="name === 'panel-right'">
      <rect x="3.5" y="4.5" width="17" height="15" rx="2.5" />
      <path d="M14.5 4.5V19.5" />
    </template>
    <template v-else-if="name === 'chevron-down'">
      <path d="M6.5 9.5L12 15L17.5 9.5" />
    </template>
    <template v-else-if="name === 'chevron-right'">
      <path d="M9.5 6.5L15 12L9.5 17.5" />
    </template>
    <template v-else-if="name === 'arrow-up-right'">
      <path d="M7.5 16.5L16.5 7.5M9.5 7.5H16.5V14.5" />
    </template>
    <template v-else-if="name === 'arrow-left'">
      <path d="M19 12H5M11 6L5 12L11 18" />
    </template>
    <template v-else-if="name === 'close'">
      <path d="M6.5 6.5L17.5 17.5M17.5 6.5L6.5 17.5" />
    </template>
    <template v-else-if="name === 'sliders'">
      <path d="M4 7H14M18 7H20M4 17H8M12 17H20" />
      <circle cx="16" cy="7" r="2" />
      <circle cx="10" cy="17" r="2" />
    </template>
    <template v-else-if="name === 'shield-check'">
      <path d="M12 3.2L19 6.2V11.5C19 16 16 19.6 12 21C8 19.6 5 16 5 11.5V6.2L12 3.2Z" />
      <path d="M8.8 12.2L11 14.4L15.4 9.8" />
    </template>
    <template v-else-if="name === 'cpu'">
      <rect x="6.5" y="6.5" width="11" height="11" rx="2" />
      <path d="M9.5 3.5V6.5M14.5 3.5V6.5M9.5 17.5V20.5M14.5 17.5V20.5M3.5 9.5H6.5M3.5 14.5H6.5M17.5 9.5H20.5M17.5 14.5H20.5" />
    </template>
    <template v-else-if="name === 'file-text'">
      <path d="M6.5 3.5H14L18.5 8V19.5C18.5 20.05 18.05 20.5 17.5 20.5H6.5C5.95 20.5 5.5 20.05 5.5 19.5V4.5C5.5 3.95 5.95 3.5 6.5 3.5Z" />
      <path d="M13.5 3.5V8.5H18.5M8.5 12.5H15.5M8.5 16H13.5" />
    </template>
    <template v-else-if="name === 'compass'">
      <circle cx="12" cy="12" r="8.5" />
      <polygon points="15.5,8.5 13.6,13.6 8.5,15.5 10.4,10.4" fill="currentColor" fill-opacity="0.16" />
    </template>
    <template v-else-if="name === 'check'">
      <path d="M5.5 12.5L10 17L18.5 7.5" />
    </template>
    <template v-else-if="name === 'upload'">
      <path d="M12 15.5V4.5M7.5 9L12 4.5L16.5 9" />
      <path d="M4.5 15.5V18.5C4.5 19.3 5.2 20 6 20H18C18.8 20 19.5 19.3 19.5 18.5V15.5" />
    </template>
    <template v-else-if="name === 'send'">
      <path d="M20.5 4L10 14.5M20.5 4L14 20.5L10 14.5L3.5 10.5L20.5 4Z" />
    </template>
    <template v-else-if="name === 'stop'">
      <rect x="6.5" y="6.5" width="11" height="11" rx="2" fill="currentColor" stroke="none" />
    </template>
    <template v-else-if="name === 'trash'">
      <path d="M4.5 7H19.5M9.5 4H14.5M7 7L7.8 19C7.85 19.6 8.35 20 8.95 20H15.05C15.65 20 16.15 19.6 16.2 19L17 7" />
    </template>
    <template v-else-if="name === 'book-open'">
      <path d="M3.5 6.5C3.5 5.4 4.4 4.5 5.5 4.5H9.5C10.9 4.5 12 5.6 12 7V19.5C12 18.4 11.1 17.5 10 17.5H5.5C4.4 17.5 3.5 16.6 3.5 15.5V6.5Z" />
      <path d="M20.5 6.5C20.5 5.4 19.6 4.5 18.5 4.5H14.5C13.1 4.5 12 5.6 12 7V19.5C12 18.4 12.9 17.5 14 17.5H18.5C19.6 17.5 20.5 16.6 20.5 15.5V6.5Z" />
    </template>
    <template v-else-if="name === 'spark'">
      <path d="M12 3.5L14.2 9.8L20.5 12L14.2 14.2L12 20.5L9.8 14.2L3.5 12L9.8 9.8L12 3.5Z" />
    </template>
  </svg>
</template>

<style scoped>
.wj-icon {
  display: block;
  flex: 0 0 auto;
}
</style>
