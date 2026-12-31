import { useChat } from "@ai-sdk/vue";
import { DefaultChatTransport } from "ai/ui";
import { computed, nextTick, ref, watch } from "vue";
import {
  createChat,
  getFiles,
  getHistory,
  stopChat,
  streamPath,
  uploadFile,
  type RoomMessage,
  type SendOptions,
} from "../api";
import { agents } from "../lib/agents";
import { fileMention } from "../lib/files";
import { textOf } from "../lib/rows";
import type { useChats } from "./useChats";

/** 目前時間, 格式和資料庫相同. */
const now = () => new Date().toLocaleString("sv-SE");

/** 目前的對話: 歷史訊息, 送出, 停止, 並和其他分頁保持同步. */
export function useRoom({ chats, refresh }: ReturnType<typeof useChats>) {
  const current = ref(Number(location.hash.slice(1)) || null); // null 代表尚未送出訊息的新對話
  const working = ref(false); // 正在送出, 載入或接收 stream
  const jumps = ref(0); // 增加時, 對話內容要捲到底部
  let openLatest = current.value === null; // 網址沒有指定對話時, 開啟最近的對話
  let loaded: number | null | undefined; // 已載入的最後一則訊息. undefined 代表需要重新載入
  let session = 0; // 切換對話時 +1, 讓進行中的工作作廢
  let connected = false; // 後端接受了最近一次 stream 的 request
  const uploaded = new WeakMap<File, { chat: number; path: string }>(); // 送出失敗後重試時, 不重複上傳

  const chat = useChat<RoomMessage>(() => ({
    id: String(current.value),
    throttle: 50,
    transport: new DefaultChatTransport<RoomMessage>({
      async fetch(...request) {
        connected = false;
        const response = await fetch(...request);
        connected = response.status === 200;
        if (connected) refresh(); // 立刻在列表顯示回應中
        return response;
      },
      prepareSendMessagesRequest: ({ id, messages, body }) => ({
        api: streamPath(id),
        body: { text: textOf(messages.at(-1)!), ...body },
      }),
      prepareReconnectToStreamRequest: ({ id }) => ({ api: streamPath(id) }),
    }),
  }));

  const item = computed(() => chats.value?.find((c) => c.id === current.value));
  const canSend = computed(() => !working.value && !item.value?.busy);
  const canStop = computed(() => chat.status.value === "streaming" || !!item.value?.busy);

  async function select(id: number | null) {
    session++;
    openLatest = false;
    working.value = false;
    loaded = undefined;
    chat.stop(); // 只關閉瀏覽器的連線, agent 會繼續執行
    current.value = id;
    history.replaceState(null, "", id ? "#" + id : location.pathname);
    await nextTick(); // useChat 在這時建立新的狀態
  }

  /** 切換對話. id 是 null 代表新對話. */
  async function open(id: number | null) {
    await select(id);
    await sync();
  }

  /** 載入歷史. 切換對話後回傳 false. */
  async function load(id: number, mine: number) {
    const messages = await getHistory(id);
    if (mine !== session) return false;
    if (loaded === undefined && !chat.messages.value.length) jumps.value++;
    chat.messages.value = messages;
    const last = messages.at(-1)?.parts.at(-1);
    loaded = last?.type === "data-reply" ? last.data.message : lastUserId(messages);
    return true;
  }

  /** 執行 work, 期間不能送出, 也不會重複同步. 切換對話後不再影響狀態. */
  async function run(work: (mine: number) => Promise<void>) {
    const mine = session;
    working.value = true;
    try {
      await work(mine);
    } catch {
      if (mine !== session) return;
      loaded = undefined; // 下次定期更新列表時重試
      working.value = false;
      return;
    }
    if (mine !== session) return;
    working.value = false;
    await refresh();
  }

  /** 列表更新後, 讓目前的對話和後端一致. */
  async function sync() {
    const id = current.value;
    if (!chats.value || working.value) return;
    if (openLatest && chats.value.length) return open(chats.value[0]!.id);
    openLatest = false;
    if (id === null) return;
    if (!item.value) return open(null); // 對話已被刪除
    if (!item.value.busy && item.value.last === loaded) return;
    await run(async (mine) => {
      if (!(await load(id, mine))) return;
      connected = false;
      await chat.resumeStream();
      if (connected && mine === session) await finish(id, mine);
    });
  }

  /** turn 結束或停止後, 以資料庫的內容為準. */
  async function finish(id: number, mine: number) {
    loaded = undefined;
    await load(id, mine);
  }

  /** 上傳檔案, 回傳要加在訊息中的 @檔案. */
  async function attach(chat: number, files: File[]) {
    const mentions: string[] = [];
    for (const file of files) {
      let saved = uploaded.get(file);
      if (saved?.chat !== chat) {
        saved = { chat, path: (await uploadFile(chat, file)).path };
        uploaded.set(file, saved);
      }
      mentions.push(fileMention(saved.path, agents.value.map((agent) => agent.name)));
    }
    return mentions.join(" ");
  }

  /** 目前對話的資料夾中的檔案. */
  const listFiles = async () => (current.value === null ? [] : getFiles(current.value));

  /** 回傳後端是否收到訊息. */
  async function send(content: string, files: File[], options: SendOptions) {
    let received = false;
    if (!canSend.value) return false;
    if (current.value === null) {
      const before = session;
      working.value = true;
      const created = await createChat(content || files.map((file) => file.name).join(" ")).catch(() => null);
      if (before !== session) return false;
      working.value = false;
      refresh();
      if (!created) return false;
      const selected = select(created.id);
      working.value = true; // 較舊的列表還沒有這個對話, 這時不能同步
      await selected;
    }
    const id = current.value!;
    await run(async (mine) => {
      const attached = await attach(id, files);
      if (mine !== session) return;
      const text = [content, attached].filter(Boolean).join("\n\n");
      const before = chat.messages.value;
      loaded = undefined;
      received = true;
      const turn = chat.sendMessage(
        { parts: [{ type: "text", text }], metadata: { time: now() } },
        { body: options },
      );
      jumps.value++;
      await turn;
      if (mine !== session) return;
      if (connected) return finish(id, mine);
      received = false;
      chat.messages.value = before;
    });
    return received;
  }

  async function stop() {
    if (current.value === null) return;
    await stopChat(current.value).catch(() => {});
    await refresh();
  }

  watch(chats, sync);

  return { current, item, messages: chat.messages, jumps, canSend, canStop, open, listFiles, send, stop };
}

const lastUserId = (messages: RoomMessage[]) => {
  const last = messages.at(-1);
  return last ? Number(last.id.slice(1)) : null;
};
