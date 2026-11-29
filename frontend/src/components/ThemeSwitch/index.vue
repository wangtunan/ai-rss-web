<template>
  <button
    type="button"
    class="theme-switch"
    :title="label"
    :aria-label="label"
    @click="emits('toggleTheme', $event)"
  >
    <svg
      v-if="props.theme === 'dark'"
      class="theme-switch__icon theme-switch__icon--filled"
      viewBox="0 0 24 24"
      aria-hidden="true"
    >
      <path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"></path>
    </svg>
    <svg v-else class="theme-switch__icon" viewBox="0 0 24 24" aria-hidden="true">
      <circle cx="12" cy="12" r="4"></circle>
      <path
        d="M12 2v2.4M12 19.6V22M4.93 4.93l1.7 1.7M17.37 17.37l1.7 1.7M2 12h2.4M19.6 12H22M4.93 19.07l1.7-1.7M17.37 6.63l1.7-1.7"
      ></path>
    </svg>
  </button>
</template>

<script setup lang="ts">
import { computed } from 'vue'

import type { ThemeMode } from '@/types/theme'

interface IProps {
  theme: ThemeMode
}

interface IEmits {
  (e: 'toggleTheme', event: MouseEvent): void
}

const props = defineProps<IProps>()
const emits = defineEmits<IEmits>()

const label = computed(() => (props.theme === 'dark' ? '切换亮色' : '切换暗色'))
</script>

<style scoped src="./index.scss" lang="scss"></style>
