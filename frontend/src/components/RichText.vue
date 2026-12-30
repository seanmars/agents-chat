<script setup lang="ts">
import { computed } from "vue";
import { colorOf } from "../lib/color";
import { parseRichText } from "../lib/richText";

// 內容都以文字節點輸出, agent 的輸出不會被當成 HTML 執行
const props = defineProps<{ text: string }>();
const tokens = computed(() => parseRichText(props.text));
const nameOf = (tag: string) => tag[1]!.toUpperCase() + tag.slice(2).toLowerCase();
</script>

<template>
  <div class="body">
    <template v-for="({ type, text: content }, i) in tokens" :key="i">
      <pre v-if="type === 'block'" v-text="content"></pre>
      <code v-else-if="type === 'code'">{{ content }}</code>
      <strong v-else-if="type === 'bold'">{{ content }}</strong>
      <span v-else-if="type === 'mention'" class="at" :style="colorOf(nameOf(content))">{{
        content
      }}</span>
      <template v-else>{{ content }}</template>
    </template>
  </div>
</template>
