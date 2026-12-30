<script setup lang="ts">
import { colorOf } from "../lib/color";

defineProps<{ names: string[]; picked: number }>();
defineEmits<{ pick: [name: string] }>();
</script>

<template>
  <div id="menu" role="listbox">
    <!-- mousedown.prevent 避免輸入框失去焦點 -->
    <div
      v-for="(name, i) in names"
      :key="name"
      role="option"
      :aria-selected="i === picked"
      :style="colorOf(name)"
      @mousedown.prevent="$emit('pick', name)"
      v-text="'@' + name + (name === 'all' ? '(全部)' : '')"
    ></div>
  </div>
</template>
