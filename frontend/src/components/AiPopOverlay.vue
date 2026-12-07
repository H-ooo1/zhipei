<template>
  <div v-if="pop" class="ai-pop-mask" @click.self="$emit('close')">
    <div class="ai-pop-card">
      <div class="ai-pop-head">
        <b>🤖 AI 多维分析 · {{ pop.name }}</b>
        <button class="ai-pop-close" @click="$emit('close')">×</button>
      </div>
      <p v-if="pop.loading" class="ai-pop-body">AI 分析中，约 5~15 秒…</p>
      <template v-else>
        <p class="ai-pop-body">{{ pop.text }}</p>
        <p class="ai-pop-src">{{ pop.source === 'ai' ? 'AI 生成 · 仅供参考，不构成投资建议' : '离线模板' }}</p>
      </template>
    </div>
  </div>
</template>

<script setup>
defineProps({ pop: { type: Object, required: true } })
defineEmits(['close'])
</script>

<style scoped>
.ai-pop-mask { position: fixed; inset: 0; background: rgba(0,0,0,.5); z-index: 100;
  display: flex; align-items: center; justify-content: center; }
.ai-pop-card { width: min(600px, 92vw); max-height: 72vh; overflow: auto;
  background: var(--bg-card); border-radius: 14px; padding: 22px 24px; box-shadow: 0 12px 40px rgba(0,0,0,.3); }
.ai-pop-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }
.ai-pop-close { background: var(--bg-subtle); border: 0; border-radius: 50%; width: 28px; height: 28px;
  font-size: 16px; cursor: pointer; color: var(--text-2); }
.ai-pop-close:hover { color: var(--c-red); }
.ai-pop-body { font-size: 13px; line-height: 1.9; white-space: pre-wrap; color: var(--text-1); }
.ai-pop-src { font-size: 11px; color: var(--text-3); margin-top: 10px; }
</style>
