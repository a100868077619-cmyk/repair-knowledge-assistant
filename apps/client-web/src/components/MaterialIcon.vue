<script setup>
import { computed } from "vue";
const props = defineProps({ name: { type: String, required: true } });
const kind = computed(() => /电路|保险/.test(props.name) ? 'circuit' : /周期|保养/.test(props.name) ? 'calendar' : /电池/.test(props.name) ? 'battery' : /滤芯/.test(props.name) ? 'filter' : /制动/.test(props.name) ? 'brake' : /传动/.test(props.name) ? 'gear' : /加注|液|油/.test(props.name) ? 'fluid' : 'manual');
</script>
<template>
  <svg viewBox="0 0 48 48" class="material-icon" aria-hidden="true" fill="none" stroke-linecap="round" stroke-linejoin="round" stroke-width="2">
    <rect x="2" y="2" width="44" height="44" rx="12" fill="#edf5fb" stroke="none" />
    <g stroke="#266897">
      <template v-if="kind === 'circuit'"><path d="M12 12h24v24H12zM17 18h6v12h8M23 24h8M19 8v4m10-4v4M19 36v4m10-4v4M8 19h4m-4 10h4m24-10h4m-4 10h4" /><circle cx="31" cy="18" r="2" stroke="#e89847" /></template>
      <template v-else-if="kind === 'calendar'"><rect x="11" y="13" width="26" height="25" rx="3" /><path d="M11 20h26M18 9v8m12-8v8M17 26h3m7 0h3m-13 6h3" /><path d="m27 32 3 3 5-6" stroke="#e89847" /></template>
      <template v-else-if="kind === 'battery'"><rect x="9" y="15" width="30" height="23" rx="3" /><path d="M15 10h5v5m8-5h5v5M14 25h8m-4-4v8m10-4h7" /><path d="M14 34h20" stroke="#e89847" /></template>
      <template v-else-if="kind === 'filter'"><path d="M11 12h26v25H11zM16 12v25m5-25v25m6-25v25m5-25v25" /><path d="M9 40h30" stroke="#e89847" /></template>
      <template v-else-if="kind === 'brake'"><circle cx="23" cy="25" r="13" /><circle cx="23" cy="25" r="4" /><path d="M32 14h7v20h-7M17 18l1 1m10-1-1 1m-10 13 1-1m10 1-1-1" /><path d="M36 18v12" stroke="#e89847" /></template>
      <template v-else-if="kind === 'gear'"><path d="m20 10 8 0 1 5 4 2 5-1 4 7-4 4v4l-5 4-5-1-4 3-7-4v-5l-4-3 1-8 5-2z" /><circle cx="25" cy="25" r="6" stroke="#e89847" /></template>
      <template v-else-if="kind === 'fluid'"><path d="M14 12h13v7l9 7v12H12V20h2zM18 8h11v4H18zM27 19l7-7 4 4-6 7" /><path d="M25 26s-5 5-5 8a5 5 0 0 0 10 0c0-3-5-8-5-8z" stroke="#e89847" /></template>
      <template v-else><path d="M24 14c-5-4-11-4-16-2v24c5-2 11-2 16 2 5-4 11-4 16-2V12c-5-2-11-2-16 2v24M13 19h6m-6 6h6m10-6h6m-6 6h6" /><path d="M24 14v24" stroke="#e89847" /></template>
    </g>
  </svg>
</template>
<style scoped>.material-icon { width:48px; height:48px; flex:none; }</style>
