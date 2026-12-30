<script setup lang="ts">
import { computed } from "vue";
import { colorOf } from "../lib/color";
import { isFinished, USER, type Row } from "../lib/rows";
import RichText from "./RichText.vue";

const { row } = defineProps<{ row: Row }>();
const speaking = computed(() => !isFinished(row));
const time = computed(() => row.time?.slice(5, 16).replace("-", "/"));
</script>

<template>
  <!-- 發言中的內容完成後才朗讀 -->
  <div
    class="row"
    :class="{
      me: row.who === USER,
      error: row.status === 'error',
      wait: speaking,
      live: speaking && row.text,
    }"
    :style="colorOf(row.who)"
    :aria-live="speaking ? 'off' : undefined"
  >
    <div class="who">
      {{ row.who === USER ? "你" : row.who }}<time v-if="time">{{ time }}</time>
    </div>
    <div v-if="speaking && !row.text" class="body">思考中…</div>
    <RichText v-else :text="row.status === 'error' ? '發言失敗:' + row.text : row.text" />
  </div>
</template>
