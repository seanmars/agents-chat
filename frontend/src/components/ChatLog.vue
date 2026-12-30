<script setup lang="ts">
import { onBeforeUpdate, onUpdated, useTemplateRef, watch } from "vue";
import type { Row } from "../lib/rows";
import ReplyRow from "./ReplyRow.vue";

const props = defineProps<{ rows: Row[]; jumps: number }>();
const HINT =
  "輸入主題並 @ 想聽的對象,例如「@all 三人團隊適合用 microservices 嗎?」。" +
  "沒有 @ 任何人時,訊息只會留在紀錄裡,之後被點名的 agent 都會讀到。";

const main = useTemplateRef("main");
let follow = false;

function scrollToEnd() {
  main.value!.scrollTop = main.value!.scrollHeight;
}

// 原本就捲到底部時, 更新後維持在底部
onBeforeUpdate(() => {
  const { scrollHeight, scrollTop, clientHeight } = main.value!;
  follow = scrollHeight - scrollTop - clientHeight < 80;
});
onUpdated(() => {
  if (follow) scrollToEnd();
});
watch(() => props.jumps, scrollToEnd, { flush: "post" });
</script>

<template>
  <main id="main" ref="main">
    <div id="log" aria-live="polite">
      <ReplyRow v-for="row in rows" :key="row.key" :row="row" />
      <p v-if="!rows.length" id="empty">{{ HINT }}</p>
    </div>
  </main>
</template>
