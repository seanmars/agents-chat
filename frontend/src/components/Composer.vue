<script setup lang="ts">
import { onMounted, ref, useTemplateRef, watch, type Ref } from "vue";
import type { SendOptions } from "../api";
import MentionMenu from "./MentionMenu.vue";

const props = defineProps<{
  names: string[];
  canSend: boolean;
  canStop: boolean;
  send: (text: string, options: SendOptions) => Promise<boolean>;
}>();
defineEmits<{ stop: [] }>();

// 直接讀寫 textarea, 不用 v-model: 輸入法選字期間 v-model 不會更新
const input = useTemplateRef("input");
const options = ref<string[]>([]); // @ 選單的選項
const picked = ref(0);
const chain = remember("chain", "0");
const mode = remember("mode", "parallel");

/** 把下拉選單的選擇存在 localStorage. */
function remember(key: string, initial: string): Ref<string> {
  const choice = ref(initial);
  try {
    choice.value = localStorage.getItem(key) || initial;
  } catch {} // 瀏覽器可能停用 localStorage
  watch(choice, (value) => {
    try {
      localStorage.setItem(key, value);
    } catch {}
  });
  return choice;
}

function typedMention() {
  const { value, selectionStart } = input.value!;
  return value.slice(0, selectionStart).match(/(^|[^A-Za-z0-9._%+-])@([\p{L}\p{N}_-]*)$/u);
}

/** 調整輸入框高度, 並更新 @ 選單. */
function suggest() {
  const box = input.value!;
  box.style.height = "auto";
  box.style.height = Math.min(box.scrollHeight + 2, 220) + "px";
  const prefix = typedMention()?.[2]!.toLowerCase();
  options.value =
    prefix === undefined
      ? []
      : [...props.names, "all"].filter((name) => name.toLowerCase().startsWith(prefix));
  picked.value = 0;
}

/** 在游標位置加入 @名字, 並取代輸入到一半的 @. */
function insertMention(name: string) {
  const box = input.value!;
  const typed = typedMention();
  const end = box.selectionStart;
  const start = typed ? end - typed[2]!.length - 1 : end;
  box.setRangeText("@" + name + " ", start, end, "end");
  options.value = [];
  box.focus();
}

function handleKey(event: KeyboardEvent) {
  if (event.isComposing || event.keyCode === 229) return; // 注音等輸入法選字時不送出
  if (options.value.length && handleMenuKey(event.key)) return event.preventDefault();
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    submit();
  }
}

/** 處理 @ 選單的按鍵. 回傳是否已處理. */
function handleMenuKey(key: string) {
  const count = options.value.length;
  if (key === "ArrowDown") picked.value = (picked.value + 1) % count;
  else if (key === "ArrowUp") picked.value = (picked.value - 1 + count) % count;
  else if (key === "Enter" || key === "Tab") insertMention(options.value[picked.value]!);
  else if (key === "Escape") options.value = [];
  else return false;
  return true;
}

async function submit() {
  const box = input.value!;
  const text = box.value.trim();
  if (!text || !props.canSend) return;
  box.value = "";
  suggest();
  const sent = await props.send(text, {
    chain: Number(chain.value),
    parallel: mode.value === "parallel",
  });
  if (!sent && !box.value) box.value = text; // 還原內容, 讓使用者重試
}

const focus = () => input.value!.focus();
onMounted(focus);
defineExpose({ insertMention, focus });
</script>

<template>
  <footer>
    <div id="box">
      <MentionMenu v-if="options.length" :names="options" :picked="picked" @pick="insertMention" />
      <slot />
      <textarea
        id="text"
        ref="input"
        rows="1"
        aria-label="訊息"
        placeholder="輸入訊息,用 @ 指定誰回應"
        @input="suggest"
        @blur="options = []"
        @keydown="handleKey"
      ></textarea>
      <div class="bar">
        <label>
          點名多位時
          <select id="mode" v-model="mode">
            <option value="parallel">同時回應</option>
            <option value="serial">依序回應</option>
          </select>
        </label>
        <label>
          Agent 互相 @ 接話
          <select id="chain" v-model="chain">
            <option value="0">關閉</option>
            <option value="4">最多 4 次</option>
            <option value="8">最多 8 次</option>
            <option value="16">最多 16 次</option>
          </select>
        </label>
        <span class="gap"></span>
        <button id="stop" :disabled="!canStop" @click="$emit('stop')">停止</button>
        <button id="send" :disabled="!canSend" @click="submit">送出</button>
      </div>
    </div>
  </footer>
</template>
