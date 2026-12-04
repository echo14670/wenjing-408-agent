<script setup>
defineProps({
  size: { type: Number, default: 36 },
  compact: { type: Boolean, default: false }
})
</script>

<template>
  <svg
    class="wj-logo"
    :width="size"
    :height="size"
    viewBox="0 0 40 40"
    fill="none"
    xmlns="http://www.w3.org/2000/svg"
    aria-hidden="true"
  >
    <defs>
      <linearGradient id="wj-brand-bg" x1="4" y1="3" x2="36" y2="38" gradientUnits="userSpaceOnUse">
        <stop offset="0%" stop-color="#1E3A5F" />
        <stop offset="100%" stop-color="#12263F" />
      </linearGradient>
      <linearGradient id="wj-brand-gold" x1="12" y1="9" x2="29" y2="30" gradientUnits="userSpaceOnUse">
        <stop offset="0%" stop-color="#F6D08A" />
        <stop offset="100%" stop-color="#D99B38" />
      </linearGradient>
    </defs>
    <!-- Rounded architectural seal background -->
    <rect x="1.5" y="1.5" width="37" height="37" rx="11" fill="url(#wj-brand-bg)" />
    <rect x="2.25" y="2.25" width="35.5" height="35.5" rx="10.25" stroke="rgba(255,255,255,0.14)" stroke-width="1" />

    <!-- Stylized "门" portal arch / open study folio -->
    <path
      d="M11 29V15.5C11 12.7386 13.2386 10.5 16 10.5H24C26.7614 10.5 29 12.7386 29 15.5V29"
      stroke="#F5F2EB"
      :stroke-width="compact ? 2.4 : 2.1"
      stroke-linecap="round"
    />

    <!-- Ascending path ("径") converging toward the beacon star -->
    <path
      d="M15.2 29.5L18.7 19.6C19.1 18.5 20.9 18.5 21.3 19.6L24.8 29.5"
      stroke="url(#wj-brand-gold)"
      :stroke-width="compact ? 2.2 : 1.9"
      stroke-linecap="round"
      stroke-linejoin="round"
    />
    <path
      d="M17.2 25.5H22.8"
      stroke="url(#wj-brand-gold)"
      stroke-width="1.6"
      stroke-linecap="round"
      opacity="0.85"
    />

    <!-- Beacon star / inquiry point at apex -->
    <circle cx="20" cy="14.6" r="2.15" fill="url(#wj-brand-gold)" />
  </svg>
</template>

<style scoped>
.wj-logo {
  display: block;
  flex: 0 0 auto;
  filter: drop-shadow(0 2px 6px rgba(18, 38, 63, 0.18));
}
</style>
