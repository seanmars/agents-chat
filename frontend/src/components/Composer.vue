<script setup lang="ts">
import { computed, onMounted, ref, shallowRef, useTemplateRef, watch, type Ref } from "vue";
import { MAX_UPLOAD, type SendOptions } from "../api";
import { fileMention, searchFiles } from "../lib/files";
import AttachmentPreview from "./AttachmentPreview.vue";
import MentionMenu, { type MentionOption } from "./MentionMenu.vue";

const MAX_FILE_OPTIONS = 50;

const props = defineProps<{
  names: string[];
  canSend: boolean;
  canStop: boolean;
  listFiles: () => Promise<string[]>;
  send: (text: string, files: File[], options: SendOptions) => Promise<boolean>;
}>();
defineEmits<{ stop: [] }>();

// 直接讀寫 textarea, 不用 v-model: 輸入法選字期間 v-model 不會更新
const input = useTemplateRef("input");
const chooser = useTemplateRef("chooser");
const attachments = shallowRef<{ id: number; file: File }[]>([]); // 送出時才上傳
const problem = ref(""); // 附件無法加入或送出的原因
const query = ref<string | null>(null); // 輸入到一半的 @ 之後的文字. null 代表不顯示選單
const folderFiles = shallowRef<string[]>([]);
const picked = ref(0);
let nextId = 0;
let listing = 0; // 讓較早開始的檔案列表作廢

const options = computed<MentionOption[]>(() => {
  const typed = query.value;
  if (typed === null) return [];
  const names = [...props.names, "all"].filter((name) => name.toLowerCase().startsWith(typed));
  const files = searchFiles(folderFiles.value, typed).slice(0, MAX_FILE_OPTIONS);
  return [
    ...names.map((name) => ({ kind: "agent" as const, name })),
    ...files.map((name) => ({ kind: "file" as const, name })),
  ];
});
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
  return value.slice(0, selectionStart).match(/(^|[^A-Za-z0-9._%+-])@("[^"\n]*|[^\s@"]*)$/);
}

/** 調整輸入框高度, 並更新 @ 選單. */
function suggest() {
  const box = input.value!;
  box.style.height = "auto";
  box.style.height = Math.min(box.scrollHeight + 2, 220) + "px";
  const typed = typedMention()?.[2]!.replace('"', "").toLowerCase() ?? null;
  if (typed !== null && query.value === null) loadFiles();
  query.value = typed;
  picked.value = 0;
}

async function loadFiles() {
  const mine = ++listing;
  folderFiles.value = [];
  const files = await props.listFiles().catch(() => []);
  if (mine === listing) folderFiles.value = files;
}

const insertMention = (name: string) => insert("@" + name);
const pick = ({ kind, name }: MentionOption) =>
  kind === "file" ? insert(fileMention(name, props.names)) : insertMention(name);

/** 在游標位置加入 mention, 並取代輸入到一半的 @. */
function insert(mention: string) {
  const box = input.value!;
  const typed = typedMention();
  const end = box.selectionStart;
  const start = typed ? end - typed[2]!.length - 1 : end;
  box.setRangeText(mention + " ", start, end, "end");
  query.value = null;
  box.focus();
}

function addAttachments() {
  const files = [...chooser.value!.files!];
  chooser.value!.value = ""; // 移除後可以再選同一個檔案
  const large = files.filter((file) => file.size > MAX_UPLOAD);
  problem.value = large.length
    ? `檔案不能超過 ${MAX_UPLOAD / 1024 / 1024} MB:${large.map((file) => file.name).join("、")}`
    : "";
  const added = files.filter((file) => !large.includes(file));
  attachments.value = [...attachments.value, ...added.map((file) => ({ id: nextId++, file }))];
  focus();
}

function removeAttachment(id: number) {
  attachments.value = attachments.value.filter((attachment) => attachment.id !== id);
  focus();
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
  else if (key === "Enter" || key === "Tab") pick(options.value[picked.value]!);
  else if (key === "Escape") query.value = null;
  else return false;
  return true;
}

async function submit() {
  const box = input.value!;
  const text = box.value.trim();
  const attached = attachments.value;
  if ((!text && !attached.length) || !props.canSend) return;
  box.value = "";
  attachments.value = [];
  problem.value = "";
  suggest();
  const sent = await props.send(text, attached.map(({ file }) => file), {
    chain: Number(chain.value),
    parallel: mode.value === "parallel",
  });
  if (sent) return;
  if (!box.value) box.value = text; // 還原內容, 讓使用者重試
  attachments.value = [...attached, ...attachments.value];
  if (attached.length) problem.value = "訊息和附件沒有送出,請再試一次";
}

const focus = () => input.value!.focus();
onMounted(focus);
defineExpose({ insertMention, focus });
</script>

<template>
  <footer>
    <div id="box">
      <MentionMenu v-if="options.length" :options="options" :picked="picked" @pick="pick" />
      <slot />
      <ul v-if="attachments.length" id="attachments" aria-label="附件">
        <AttachmentPreview
          v-for="{ id, file } in attachments"
          :key="id"
          :file="file"
          @remove="removeAttachment(id)"
        />
      </ul>
      <p v-if="problem" id="problem" role="alert">{{ problem }}</p>
      <textarea
        id="text"
        ref="input"
        rows="1"
        aria-label="訊息"
        placeholder="輸入訊息,用 @ 指定誰回應或選擇檔案"
        @input="suggest"
        @blur="query = null"
        @keydown="handleKey"
      ></textarea>
      <div class="bar">
        <button id="attach" aria-label="加入檔案或圖片" title="加入檔案或圖片" @click="chooser!.click()">
          +
        </button>
        <input ref="chooser" type="file" multiple hidden @change="addAttachments" />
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
