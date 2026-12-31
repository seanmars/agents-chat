<script setup lang="ts">
import { computed, ref, useTemplateRef, watch } from "vue";
import AgentDetails from "./components/AgentDetails.vue";
import AgentSeats from "./components/AgentSeats.vue";
import ChatList from "./components/ChatList.vue";
import ChatLog from "./components/ChatLog.vue";
import Composer from "./components/Composer.vue";
import FolderButton from "./components/FolderButton.vue";
import ThemeToggle from "./components/ThemeToggle.vue";
import { useChats } from "./composables/useChats";
import { useRoom } from "./composables/useRoom";
import { exportMarkdown } from "./lib/exportMarkdown";
import { isFinished, toRows, unfinished } from "./lib/rows";

const list = useChats();
const { chats, agents, offline, refresh, remove } = list;
const { current, item, messages, jumps, canSend, canStop, open, listFiles, send, stop } = useRoom(list);

const composer = useTemplateRef("composer");
const sidebar = ref(false); // 窄螢幕的對話列表是浮動的
const rows = computed(() => toRows(messages.value));
const names = computed(() => agents.value.map((agent) => agent.name));

function openChat(id: number | null) {
  open(id);
  showRoom();
}

/** 收起對話列表, 讓使用者可以直接輸入. */
function showRoom() {
  sidebar.value = false;
  composer.value!.focus();
}

// 目前的對話被刪除時, useRoom 會改為新對話
watch(current, (id) => {
  if (id === null) showRoom();
});
</script>

<template>
  <div class="app" :class="{ nav: sidebar }">
    <div id="side">
      <ChatList
        :chats="chats ?? []"
        :current="current"
        :remove="remove"
        @open="openChat"
        @failed="refresh"
      />
      <AgentDetails :agents="agents" />
    </div>
    <div id="room" @click="sidebar = false">
      <header>
        <button id="toggle" @click.stop="sidebar = true">對話列表</button>
        <h1>{{ item?.title || "新對話" }}</h1>
        <span v-show="offline" id="net" role="status">與程式的連線中斷</span>
        <FolderButton :folder="item?.folder" />
        <button
          id="export"
          :disabled="!rows.length"
          @click="exportMarkdown(item?.title || '對話', rows.filter(isFinished))"
        >
          匯出 Markdown
        </button>
        <ThemeToggle />
      </header>
      <ChatLog :rows="rows" :jumps="jumps" />
      <Composer
        ref="composer"
        :names="names"
        :can-send="canSend"
        :can-stop="canStop"
        :list-files="listFiles"
        :send="send"
        @stop="stop"
      >
        <AgentSeats
          :agents="agents"
          :replies="unfinished(messages)"
          @pick="composer!.insertMention($event)"
        />
      </Composer>
    </div>
  </div>
</template>
