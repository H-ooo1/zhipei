<template>
  <div class="home">
    <!-- Hero -->
    <section class="hero">
      <div class="hero-inner">
        <p class="eyebrow">投资者风险适配与模拟交易系统</p>
        <h1>先测评，后交易。<br/>超配拦截，全程留痕。</h1>
        <div class="cta">
          <RouterLink class="btn primary" to="/assessment">开始风险测评</RouterLink>
          <RouterLink class="btn ghost" to="/trade">进入模拟交易</RouterLink>
        </div>
      </div>
    </section>

    <!-- 市场概览 -->
    <MarketOverview />

    <!-- 快捷入口 -->
    <section class="entries">
      <RouterLink v-for="e in entries" :key="e.title" :to="e.to" class="entry">
        <span class="icon">{{ e.icon }}</span>
        <div>
          <h3>{{ e.title }}</h3>
          <p>{{ e.desc }}</p>
        </div>
        <span class="arrow">›</span>
      </RouterLink>
    </section>

    <p class="disclaimer">
      课程演示项目 · 全部交易为模拟盘，不涉及真实资金 · 内容不构成投资建议
    </p>

    <!-- 问AI 浮窗 -->
    <button class="ai-fab" @click="aiOpen = !aiOpen">🤖 问AI</button>
    <div v-if="aiOpen" class="ai-panel">
      <div class="ai-head">
        <b>🤖 AI 投资教育助手</b>
        <button class="mini" @click="aiOpen = false">收起</button>
      </div>
      <p class="ai-tip">投资概念、费用、风险的解释与适当性提示。不推荐个股，不构成投资建议。</p>
      <div class="ai-msgs" ref="msgsRef">
        <div v-if="!messages.length" class="ai-welcome">
          试试问我：<button class="chip" @click="askQuick('什么是最大回撤？')">什么是最大回撤？</button>
          <button class="chip" @click="askQuick('佣金和管理费有什么区别？')">佣金和管理费的区别</button>
          <button class="chip" @click="askQuick('风险测评的等级是怎么算的？')">等级怎么算？</button>
        </div>
        <div v-for="(m, i) in messages" :key="i" class="ai-msg" :class="m.role">
          <p>{{ m.text }}</p>
          <span v-if="m.source" class="ai-src">
            {{ m.source === 'ai' ? '大模型生成' : 'AI 暂不可用（降级文案）' }}
          </span>
        </div>
        <div v-if="asking" class="ai-msg ai"><p class="dots">正在思考…</p></div>
      </div>
      <div class="ai-input">
        <input v-model.trim="aiQuestion" maxlength="200" placeholder="输入你的问题…"
               @keyup.enter="ask" :disabled="asking" />
        <button class="mini send" :disabled="asking || !aiQuestion" @click="ask">发送</button>
      </div>
      <p v-if="aiError" class="ai-error">{{ aiError }}</p>
    </div>
  </div>
</template>

<script setup>
import { nextTick, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import api, { getToken } from '../api'
import MarketOverview from '../components/MarketOverview.vue'

const entries = [
  { icon: '📋', title: '风险测评', desc: '10 题定 C1–C10 风险等级', to: '/assessment' },
  { icon: '🛡️', title: '模拟交易', desc: '适配检查 · 放行/警示/拦截', to: '/trade' },
  { icon: '💼', title: '我的持仓', desc: '费用揭示 · 资产总览', to: '/positions' },
  { icon: '📈', title: '行情与画像', desc: 'K线 · 板块 · 资金流向', to: '/market' },
]

/* 问AI */
const aiOpen = ref(false)
const aiQuestion = ref('')
const messages = ref([])
const asking = ref(false)
const aiError = ref('')
const msgsRef = ref(null)

function scrollMsgs() {
  nextTick(() => {
    if (msgsRef.value) msgsRef.value.scrollTop = msgsRef.value.scrollHeight
  })
}

function askQuick(q) {
  aiQuestion.value = q
  ask()
}

async function ask() {
  if (asking.value || !aiQuestion.value) return
  if (!getToken()) {
    aiError.value = '请先登录后使用问AI'
    return
  }
  const q = aiQuestion.value
  aiQuestion.value = ''
  aiError.value = ''
  messages.value.push({ role: 'user', text: q })
  asking.value = true
  scrollMsgs()
  try {
    const { data } = await api.post('/ai/ask', { question: q })
    messages.value.push({ role: 'ai', text: data.answer, source: data.source })
  } catch {
    aiError.value = '问答失败，请稍后重试'
  } finally {
    asking.value = false
    scrollMsgs()
  }
}

onMounted(() => { /* 市场概览组件自带加载 */ })
</script>

<style scoped>
.home { display: grid; gap: 20px; }

.hero {
  border-radius: 16px; padding: 52px 44px;
  background: linear-gradient(135deg, #1a56db 0%, #3b82f6 55%, #60a5fa 100%);
  color: #fff;
}
.eyebrow { font-size: 13px; opacity: .85; letter-spacing: 2px; margin-bottom: 12px; }
.hero h1 { font-size: 34px; line-height: 1.5; margin-bottom: 22px; }
.cta { display: flex; gap: 12px; }
.btn { padding: 12px 30px; border-radius: 10px; text-decoration: none; font-size: 15px; font-weight: 600; }
.btn.primary { background: #fff; color: #1a56db; }
.btn.ghost { border: 1.5px solid rgba(255,255,255,.7); color: #fff; }

.entries { display: grid; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); gap: 12px; }
.entry { background: #fff; border-radius: 12px; padding: 18px 20px; display: flex; align-items: center; gap: 14px;
  text-decoration: none; color: inherit; box-shadow: 0 1px 4px rgba(0,0,0,.06); transition: transform .15s; }
.entry:hover { transform: translateY(-2px); }
.entry .icon { font-size: 26px; }
.entry h3 { font-size: 15px; margin-bottom: 3px; }
.entry p { font-size: 12px; color: #5e6d82; }
.entry .arrow { margin-left: auto; font-size: 20px; color: #b6c6e8; }

.disclaimer { text-align: center; font-size: 12px; color: #8492a6; padding: 4px 0 12px; }

/* 问AI 浮窗 */
.ai-fab {
  position: fixed; right: 24px; bottom: 24px; z-index: 50;
  background: #1a56db; color: #fff; border: 0; border-radius: 24px;
  padding: 12px 22px; font-size: 15px; font-weight: 600; cursor: pointer;
  box-shadow: 0 4px 16px rgba(26,86,219,.4);
}
.ai-panel {
  position: fixed; right: 24px; bottom: 80px; z-index: 50;
  width: 380px; max-height: 520px; display: flex; flex-direction: column;
  background: #fff; border-radius: 14px; box-shadow: 0 8px 32px rgba(0,0,0,.18);
  overflow: hidden;
}
.ai-head { display: flex; justify-content: space-between; align-items: center; padding: 14px 16px; background: #1a56db; color: #fff; }
.ai-head .mini { background: rgba(255,255,255,.2); border: 0; color: #fff; border-radius: 6px; padding: 3px 10px; cursor: pointer; }
.ai-tip { font-size: 11px; color: #8492a6; padding: 8px 16px 0; }
.ai-msgs { flex: 1; overflow-y: auto; padding: 12px 16px; display: flex; flex-direction: column; gap: 10px; min-height: 220px; }
.ai-welcome { font-size: 12px; color: #5e6d82; display: flex; flex-direction: column; gap: 6px; }
.chip { border: 1px solid #c9d7f5; background: #f2f6ff; color: #1a56db; border-radius: 12px; padding: 4px 12px; cursor: pointer; font-size: 12px; text-align: left; }
.ai-msg { max-width: 88%; padding: 10px 12px; border-radius: 10px; font-size: 13px; line-height: 1.7; }
.ai-msg.user { align-self: flex-end; background: #1a56db; color: #fff; }
.ai-msg.ai { align-self: flex-start; background: #f2f6ff; border: 1px solid #dbe6fb; }
.ai-src { display: block; font-size: 10px; color: #8492a6; margin-top: 4px; }
.dots { color: #8492a6; }
.ai-input { display: flex; gap: 8px; padding: 12px 16px; border-top: 1px solid #eef1f5; }
.ai-input input { flex: 1; padding: 9px 12px; border: 1px solid #dcdfe6; border-radius: 8px; box-sizing: border-box; }
.mini.send { background: #1a56db; color: #fff; border: 0; border-radius: 8px; padding: 0 18px; cursor: pointer; }
.mini.send:disabled { background: #5a7fd6; }
.ai-error { color: #d33; font-size: 12px; padding: 0 16px 10px; }
@media (max-width: 480px) { .ai-panel { width: calc(100vw - 32px); right: 16px; } }
</style>
