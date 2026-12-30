<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, useTemplateRef } from "vue";
import { searchChats, type ChatItem } from "../api";

const props = defineProps<{
  chats: ChatItem[];
  current: number | null;
  remove: (id: number) => Promise<boolean>;
}>();
const emit = defineEmits<{ open: [id: number | null]; failed: [] }>();

const list = useTemplateRef("list");
const query = ref("");
const results = ref<ChatItem[] | null>(null); // 搜尋結果, null 代表沒有在搜尋
const confirming = ref<number | null>(null); // 等待確認刪除的對話 ID
const shown = computed(() => results.value ?? props.chats);
let timer: ReturnType<typeof setTimeout>;

function detailOf(chat: ChatItem) {
  if (props.chats.find((c) => c.id === chat.id)?.busy) return "回應中…";
  return chat.snippet || chat.updated.slice(0, 16).replaceAll("-", "/");
}

function searchLater() {
  clearTimeout(timer);
  timer = setTimeout(search, 200);
}

async function search() {
  const text = query.value.trim();
  if (!text) {
    results.value = null;
    return;
  }
  try {
    const found = await searchChats(text);
    if (text === query.value.trim()) results.value = found; // 等待期間關鍵字可能已經改變
  } catch {
    emit("failed");
  }
}

async function remove(id: number) {
  if (confirming.value !== id) {
    confirming.value = id;
    await nextTick();
    list.value?.querySelector<HTMLElement>(".sure")?.focus();
    return;
  }
  confirming.value = null;
  if (!(await props.remove(id))) return;
  results.value = results.value?.filter((c) => c.id !== id) ?? null;
}

function cancelDelete(event: MouseEvent) {
  if (!(event.target as Element).closest(".del")) confirming.value = null;
}
onMounted(() => document.addEventListener("click", cancelDelete, true));
onBeforeUnmount(() => document.removeEventListener("click", cancelDelete, true));
</script>

<template>
  <nav id="side" aria-label="對話列表">
    <div class="top">
      <button id="new" @click="$emit('open', null)">開新對話</button>
      <input
        id="find"
        v-model="query"
        type="search"
        placeholder="搜尋對話"
        aria-label="搜尋對話"
        @input="searchLater"
      />
    </div>
    <ul id="list" ref="list">
      <li v-for="chat in shown" :key="chat.id" :class="{ on: chat.id === current }">
        <button class="open" :title="chat.title" @click="$emit('open', chat.id)">
          <b>{{ chat.title }}</b><small>{{ detailOf(chat) }}</small>
        </button>
        <button class="del" :class="{ sure: confirming === chat.id }" @click="remove(chat.id)">
          {{ confirming === chat.id ? "確定刪除" : "刪除" }}
        </button>
      </li>
      <li v-if="!shown.length" id="none">{{ results ? "找不到符合的對話" : "還沒有對話" }}</li>
    </ul>
  </nav>
</template>
