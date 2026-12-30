import { onScopeDispose, ref, shallowRef } from "vue";
import { deleteChat, getAgents, getChats, type Agent, type ChatItem } from "../api";

const INTERVAL = 2000;

/** 對話列表和 agent. 定期更新, 也用來判斷連線是否中斷. */
export function useChats() {
  const chats = shallowRef<ChatItem[]>();
  const agents = shallowRef<Agent[]>([]);
  const offline = ref(false);
  let latest = 0;
  let timer: ReturnType<typeof setTimeout>;
  let disposed = false;

  /** 立刻更新列表. 較早送出的更新會作廢, 所以舊的回應不會蓋掉新的狀態. */
  async function refresh() {
    clearTimeout(timer);
    const turn = ++latest;
    try {
      if (!agents.value.length) agents.value = await getAgents();
      const next = await getChats();
      if (turn !== latest) return;
      offline.value = false;
      chats.value = next;
    } catch {
      if (turn !== latest) return;
      offline.value = true;
    }
    if (!disposed) timer = setTimeout(refresh, INTERVAL);
  }

  /** 回傳是否成功. */
  async function remove(id: number) {
    const done = await deleteChat(id).then(() => true, () => false);
    await refresh();
    return done;
  }

  refresh();
  onScopeDispose(() => {
    disposed = true;
    clearTimeout(timer);
  });
  return { chats, agents, offline, refresh, remove };
}
