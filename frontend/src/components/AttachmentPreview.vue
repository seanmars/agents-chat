<script setup lang="ts">
import { onBeforeUnmount, ref } from "vue";

const { file } = defineProps<{ file: File }>();
defineEmits<{ remove: [] }>();

const url = URL.createObjectURL(file);
const isImage = ref(file.type.startsWith("image/")); // 瀏覽器無法顯示的圖片格式會改成 false
const extension = file.name.match(/\.([^.]{1,5})$/)?.[1]?.toUpperCase() ?? "檔案";
onBeforeUnmount(() => URL.revokeObjectURL(url));
</script>

<template>
  <li :title="file.name">
    <img v-if="isImage" :src="url" :alt="file.name" @error="isImage = false" />
    <template v-else>
      <b>{{ extension }}</b>
      <span>{{ file.name }}</span>
    </template>
    <button :aria-label="`移除 ${file.name}`" @click="$emit('remove')">×</button>
  </li>
</template>
