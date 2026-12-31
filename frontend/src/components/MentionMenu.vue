<script lang="ts">
export type MentionOption = { kind: "agent" | "file"; name: string };
</script>

<script setup lang="ts">
import { useTemplateRef, watch } from "vue";
import { colorOf } from "../lib/color";

const props = defineProps<{ options: MentionOption[]; picked: number }>();
defineEmits<{ pick: [option: MentionOption] }>();

const items = useTemplateRef("items");
watch(
  () => props.picked,
  (picked) => items.value?.[picked]?.scrollIntoView({ block: "nearest" }),
  { flush: "post" },
);
</script>

<template>
  <div id="menu" role="listbox">
    <!-- mousedown.prevent 避免輸入框失去焦點 -->
    <div
      v-for="(option, i) in options"
      :key="option.kind + option.name"
      ref="items"
      role="option"
      :aria-selected="i === picked"
      :class="option.kind"
      :style="option.kind === 'agent' ? colorOf(option.name) : undefined"
      :title="option.name"
      @mousedown.prevent="$emit('pick', option)"
      v-text="'@' + option.name + (option.name === 'all' ? '(全部)' : '')"
    ></div>
  </div>
</template>
