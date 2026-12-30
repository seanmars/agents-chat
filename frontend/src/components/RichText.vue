<script setup lang="ts">
import { computed } from "vue";
import { agents } from "../lib/agents";
import { colorOf } from "../lib/color";
import { parseRichText } from "../lib/richText";

// 內容都以文字節點輸出, agent 的輸出不會被當成 HTML 執行
const props = defineProps<{ text: string }>();
const names = computed(() => agents.value.map((agent) => agent.name));
const tokens = computed(() => parseRichText(props.text, names.value));
</script>

<template>
  <div class="body">
    <template v-for="({ type, text: content }, i) in tokens" :key="i">
      <pre v-if="type === 'block'" v-text="content"></pre>
      <code v-else-if="type === 'code'">{{ content }}</code>
      <strong v-else-if="type === 'bold'">{{ content }}</strong>
      <span v-else-if="type === 'mention'" class="at" :style="colorOf(content.slice(1))">{{
        content
      }}</span>
      <template v-else>{{ content }}</template>
    </template>
  </div>
</template>
