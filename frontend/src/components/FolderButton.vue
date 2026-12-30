<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from "vue";

/** folder 是目前對話的資料夾. 新對話還沒有資料夾. */
const props = defineProps<{ folder?: string }>();

const LABEL = "複製資料夾路徑";
const label = ref(LABEL);
let timer: ReturnType<typeof setTimeout>;

function reset() {
  clearTimeout(timer);
  label.value = LABEL;
}

async function copy() {
  const folder = props.folder!;
  const done = await navigator.clipboard.writeText(folder).then(() => true, () => false);
  if (folder !== props.folder) return; // 等待期間切換了對話
  reset();
  label.value = done ? "已複製路徑" : "無法複製路徑";
  timer = setTimeout(reset, 2000);
}

watch(() => props.folder, reset);
onBeforeUnmount(() => clearTimeout(timer));
</script>

<template>
  <button :disabled="!folder" :title="folder" @click="copy">{{ label }}</button>
</template>
