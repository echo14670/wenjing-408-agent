<script setup>
defineProps({ name: { type: String, required: true } })

const paths = {
  home: 'M3 10.5 12 3l9 7.5V21h-6v-6H9v6H3Z',
  quiz: 'M7 4H5a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V6a2 2 0 0 0-2-2h-2M8 3h8v4H8z M7 13l3 3 6-6',
  history: 'M3 21v-7h4v7z M10 21V9h4v12z M17 21V3h4v18z',
  materials: 'M3 8V6a2 2 0 0 1 2-2h5l3 3h6a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8z M3 9h18',
  ds: 'M12 9a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z M5 21a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z M19 21a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z M10.4 8.6l-3.8 6.8m7-6.8 3.8 6.8',
  co: 'M8 6V3m4 3V3m4 3V3M8 21v-3m4 3v-3m4 3v-3M3 8h3m-3 4h3m-3 4h3m12-8h3m-3 4h3m-3 4h3M8 6h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2Z',
  os: 'm12 3 9 5-9 5-9-5 9-5ZM3 12l9 5 9-5M3 16l9 5 9-5',
  cn: 'M12 13v8m0-8a2 2 0 1 0 0-4 2 2 0 0 0 0 4ZM8 7a5.7 5.7 0 0 0 0 8m8-8a5.7 5.7 0 0 1 0 8M5 4a10 10 0 0 0 0 14M19 4a10 10 0 0 1 0 14',
  settings: 'M10 3h4l.5 2.3 1.7 1 2.3-.8 2 3.5-1.8 1.5v2l1.8 1.5-2 3.5-2.3-.8-1.7 1-.5 2.3h-4l-.5-2.3-1.7-1-2.3.8-2-3.5 1.8-1.5v-2L3.5 9l2-3.5 2.3.8 1.7-1L10 3Z M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z'
}
</script>

<template>
  <svg class="wb-nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"
    stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">
    <path :d="paths[name]" />
  </svg>
</template>

<style scoped>
.wb-nav-icon { display: block; flex: 0 0 auto; width: 18px; height: 18px; }
</style>
