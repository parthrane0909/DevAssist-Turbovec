<script setup lang="ts">
import { onMounted } from 'vue'

import AnimatedParticleBackground from './components/AnimatedParticleBackground.vue'
import ChatWindow from './components/ChatWindow.vue'
import ContextPanel from './components/ContextPanel.vue'
import LibraryPanel from './components/LibraryPanel.vue'
import Sidebar from './components/Sidebar.vue'
import { useChatStore } from './stores/chatStore'
import { useSession } from './composables/useSession'

const chat = useChatStore()
const { initialize } = useSession()

onMounted(() => { void initialize() })
</script>

<template>
  <div class="relative flex h-screen w-screen overflow-hidden bg-[#050505] text-[var(--color-ink)]">
    <!-- cinematic animated monochrome particle-wave atmosphere (exact provided image) -->
    <AnimatedParticleBackground />

    <!-- mobile drawer overlay -->
    <button
      v-if="chat.sidebarOpen"
      type="button"
      class="fixed inset-0 z-20 bg-black/50 md:hidden"
      aria-label="Close menu"
      @click="chat.toggleSidebar()"
    />

    <Sidebar
      class="relative z-10 max-md:fixed max-md:inset-y-0 max-md:left-0 max-md:z-30 max-md:h-screen"
      :class="chat.sidebarOpen ? '' : 'max-md:hidden'"
      @toggle-library="chat.toggleKnowledge()"
      @toggle-context="chat.toggleContext()"
    />

    <LibraryPanel
      v-if="chat.knowledgeOpen"
      class="relative z-10"
    />

    <ChatWindow class="relative z-[1] flex min-h-0 min-w-0 flex-1 flex-col" />

    <ContextPanel
      v-if="chat.contextOpen"
      class="relative z-10 max-lg:fixed max-lg:inset-y-0 max-lg:right-0 max-lg:z-30 max-lg:h-screen"
    />
  </div>
</template>
