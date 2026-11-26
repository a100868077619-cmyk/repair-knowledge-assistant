<script setup>
import { computed } from "vue";
const props = defineProps({ name: { type: String, required: true }, initial: { type: String, default: "" } });
const hash = computed(() => [...props.name].reduce((n, ch) => (n * 31 + ch.codePointAt(0)) >>> 0, 0));
const color = computed(() => ["#1b3d6e", "#004987", "#35363a", "#2e6571"][hash.value % 4]);
const letter = computed(() => props.initial || props.name.trim().slice(0, 1));
</script>
<template>
  <svg class="brand-mark" viewBox="0 0 40 40" role="img" :aria-label="`${name}目录标识`">
    <rect width="40" height="40" rx="5" :fill="color" />
    <path v-if="hash % 2" d="M20 3 36 20 20 37 4 20Z" fill="none" stroke="#ffffff" stroke-opacity=".35" />
    <circle v-else cx="20" cy="20" r="16" fill="none" stroke="#ffffff" stroke-opacity=".35" />
    <text x="20" y="26" text-anchor="middle" fill="white" font-size="18" font-family="sans-serif" font-weight="700">{{ letter }}</text>
  </svg>
</template>
<style scoped>.brand-mark { width:38px; height:38px; flex:none; }</style>
