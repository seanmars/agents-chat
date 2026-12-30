<script setup lang="ts">
import type { Agent, Reply } from "../api";
import { colorOf } from "../lib/color";

const props = defineProps<{ agents: Agent[]; replies: Reply[] }>();
defineEmits<{ pick: [name: string] }>();

const isSpeaking = (name: string) =>
  props.replies.some((r) => r.who === name && r.status !== "queued");

function statusOf({ name, installed }: Agent) {
  if (!installed) return "未安裝";
  if (isSpeaking(name)) return "思考中";
  return props.replies.some((r) => r.who === name) ? "排隊中" : "";
}

const settingOf = ({ provider, model, effort }: Agent) =>
  [provider, model, effort].filter(Boolean).join(" / ");
</script>

<template>
  <div id="seats">
    <button
      v-for="agent in agents"
      :key="agent.name"
      class="seat"
      :class="{ on: isSpeaking(agent.name) }"
      :style="colorOf(agent.name)"
      :title="settingOf(agent)"
      @click="$emit('pick', agent.name)"
      >@{{ agent.name }}<small v-if="statusOf(agent)">{{ statusOf(agent) }}</small></button
    >
  </div>
</template>
