<template>
  <div v-if="pop" class="ai-pop-mask" @click.self="$emit('close')">
    <div class="ai-pop-card">
      <div class="ai-pop-head">
        <b>🤖 AI 多维分析 · {{ pop.name }}</b>
        <button class="ai-pop-close" @click="$emit('close')">×</button>
      </div>
      <div v-if="pop.loading" class="ai-loading">
        <div class="ai-progress"><div class="ai-progress-bar"></div></div>
        <p class="ai-loading-text">正在汇总技术面、量能、财报与消息面… <span class="ai-elapsed">{{ elapsed }}s</span></p>
        <p class="ai-loading-sub">首次分析约 15~45 秒（AI 深度思考需要时间）；已分析过的标的秒回</p>
      </div>
      <template v-else>
        <p class="ai-pop-body">{{ pop.text }}</p>
        <p class="ai-pop-src">
          {{ pop.source === 'ai' ? '🤖 AI 生成 · 仅供参考，不构成投资建议' : pop.source === 'error' ? '⚠️ 生成失败 · 可关闭后重试' : '📄 离线速览 · 数据真实，AI 点评暂不可用' }}
        </p>
        <button v-if="pop.source === 'error'" class="ai-retry" @click="$emit('retry')">重试</button>
      </template>
    </div>
  </div>
</template>

<script setup>
import { ref, watch, onUnmounted } from 'vue'

const props = defineProps({ pop: { type: Object, required: true } })
defineEmits(['close', 'retry'])

const elapsed = ref(0)
let timer = null
function startTimer() {
  elapsed.value = 0
  if (timer) clearInterval(timer)
  timer = setInterval(() => { elapsed.value++ }, 1000)
}
watch(() => props.pop, (v) => { if (v && v.loading) startTimer() }, { immediate: true })
onUnmounted(() => { if (timer) clearInterval(timer) })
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
.ai-loading { padding: 8px 0; }
.ai-progress { height: 4px; background: var(--bg-subtle); border-radius: 999px; overflow: hidden; }
.ai-progress-bar { height: 100%; width: 40%; border-radius: 999px;
  background: linear-gradient(90deg, var(--c-blue), var(--c-amber));
  animation: aiSlide 1.4s ease-in-out infinite; }
@keyframes aiSlide { 0% { margin-left: -40%; } 100% { margin-left: 100%; } }
.ai-loading-text { font-size: 13px; margin-top: 14px; color: var(--text-1); }
.ai-loading-sub { font-size: 11px; color: var(--text-3); margin-top: 6px; }
.ai-retry { margin-top: 10px; background: var(--tint-blue); color: var(--c-blue);
  border: 1px solid var(--c-blue); border-radius: 8px; padding: 6px 18px; cursor: pointer; font-size: 12px; }
</style>
