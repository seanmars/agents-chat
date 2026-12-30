<script setup lang="ts">
import type { Agent } from "../api";
import { colorOf } from "../lib/color";

defineProps<{ agents: Agent[] }>();
</script>

<template>
  <section v-if="agents.length" id="agents" aria-labelledby="agents-title">
    <h2 id="agents-title">Agent 資訊</h2>
    <ul>
      <li v-for="agent in agents" :key="agent.name">
        <b :style="colorOf(agent.name)">{{ agent.name }}</b>
        <span>{{ agent.provider }}</span>
        <span>{{ agent.model }}</span>
        <span>{{ agent.effort ? `effort ${agent.effort}` : "無 effort" }}</span>
        <em v-if="!agent.installed">未安裝 CLI</em>
      </li>
    </ul>
  </section>
</template>
