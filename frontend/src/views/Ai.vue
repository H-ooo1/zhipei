<template>
  <div class="ai-page">
    <div class="ai-side card">
      <h2>🤖 AI 投资教育助手</h2>
      <p class="desc">
        由大模型驱动的投资知识问答，回答会<b>结合你的风险测评等级</b>给出适当性提示。
      </p>
      <p class="cap">能问：</p>
      <ul>
        <li>投资概念解释（回撤、夏普、市盈率…）</li>
        <li>费用与成本知识（佣金、管理费…）</li>
        <li>适当性与风险等级规则</li>
      </ul>
      <p class="cap">不会做：</p>
      <ul>
        <li>推荐具体股票或基金</li>
        <li>预测行情、承诺收益</li>
      </ul>
      <p class="warn">回答由大模型生成，仅供学习参考，不构成投资建议。</p>
      <div class="status">
        回答来源：<b>{{ lastSource === 'offline' ? '降级文案（AI 暂不可用）' : '大模型生成' }}</b>
      </div>
    </div>

    <div class="chat card">
      <div class="msgs" ref="msgsRef">
        <div v-if="!messages.length" class="welcome">
          <p>你好，我是 AI 投资教育助手。试试这些：</p>
          <button class="chip" @click="askQuick('什么是最大回撤？')">什么是最大回撤？</button>
          <button class="chip" @click="askQuick('佣金和管理费有什么区别？')">佣金和管理费有什么区别？</button>
          <button class="chip" @click="askQuick('我的风险等级是怎么计算的？')">风险等级怎么算的？</button>
          <button class="chip" @click="askQuick('为什么我的盈亏和费用有关系？')">盈亏为什么和费用有关？</button>
        </div>
        <div v-for="(m, i) in messages" :key="i" class="msg" :class="m.role">
          <p>{{ m.text }}</p>
          <span v-if="m.source" class="src">
            {{ m.source === 'ai' ? '大模型生成' : 'AI 暂不可用（降级文案）' }}
          </span>
        </div>
        <div v-if="asking" class="msg ai"><p class="dots">正在思考…（约10-20秒）</p></div>
      </div>
      <div class="input-row">
        <input v-model.trim="question" maxlength="200" placeholder="输入你的问题，回车发送…"
               @keyup.enter="ask" :disabled="asking" />
        <button class="send" :disabled="asking || !question" @click="ask">
          {{ asking ? '思考中…' : '发送' }}
        </button>
      </div>
      <p v-if="error" class="error">{{ error }}</p>
    </div>
  </div>
</template>

<script setup>
import { nextTick, onMounted, ref } from 'vue'
import api from '../api'

const question = ref('')
const messages = ref([])
const asking = ref(false)
const error = ref('')
const lastSource = ref('ai')
const msgsRef = ref(null)

function scrollMsgs() {
  nextTick(() => {
    if (msgsRef.value) msgsRef.value.scrollTop = msgsRef.value.scrollHeight
  })
}

async function askQuick(q) {
  question.value = q
  ask()
}

async function ask() {
  if (asking.value || !question.value) return
  const q = question.value
  question.value = ''
  error.value = ''
  messages.value.push({ role: 'user', text: q })
  asking.value = true
  scrollMsgs()
  try {
    const { data } = await api.post('/ai/ask', { question: q })
    messages.value.push({ role: 'ai', text: data.answer, source: data.source })
    lastSource.value = data.source
  } catch (e) {
    error.value = e.response?.data?.detail
      ? (typeof e.response.data.detail === 'string' ? e.response.data.detail : '参数有误')
      : '问答失败，请稍后重试'
  } finally {
    asking.value = false
    scrollMsgs()
  }
}

onMounted(scrollMsgs)
</script>

<style scoped>
.ai-page { display: grid; grid-template-columns: 280px 1fr; gap: 16px; align-items: stretch; }
@media (max-width: 800px) { .ai-page { grid-template-columns: 1fr; } }
.card { background: var(--bg-card); border-radius: 12px; padding: 22px; box-shadow: var(--shadow-card); }
.ai-side h2 { font-size: 16px; margin-bottom: 10px; }
.desc { font-size: 13px; color: var(--text-2); line-height: 1.8; }
.cap { font-size: 13px; font-weight: 700; margin: 12px 0 4px; }
.ai-side ul { margin: 0; padding-left: 18px; font-size: 12px; color: var(--text-2); line-height: 1.9; }
.warn { margin-top: 12px; font-size: 11px; color: var(--c-amber); background: var(--tint-amber); border-radius: 8px; padding: 8px 10px; line-height: 1.6; }
.status { margin-top: 12px; font-size: 12px; color: var(--text-2); }
.chat { display: flex; flex-direction: column; min-height: 520px; }
.msgs { flex: 1; overflow-y: auto; padding: 6px 4px; display: flex; flex-direction: column; gap: 12px; }
.welcome { font-size: 13px; color: var(--text-2); display: flex; flex-direction: column; gap: 8px; align-items: flex-start; }
.chip { border: 1px solid var(--tint-blue); background: var(--tint-blue); color: var(--c-blue); border-radius: 14px; padding: 6px 14px; cursor: pointer; font-size: 13px; }
.chip:hover { background: var(--tint-blue); }
.msg { max-width: 80%; padding: 12px 14px; border-radius: 12px; font-size: 14px; line-height: 1.8; white-space: pre-wrap; }
.msg.user { align-self: flex-end; background: var(--btn-blue); color: #fff; }
.msg.ai { align-self: flex-start; background: var(--tint-blue); border: 1px solid var(--tint-blue); }
.src { display: block; font-size: 11px; color: var(--text-3); margin-top: 6px; }
.dots { color: var(--text-3); }
.input-row { display: flex; gap: 10px; padding-top: 14px; border-top: 1px solid var(--border); }
.input-row input { flex: 1; padding: 11px 14px; border: 1px solid var(--border-strong); border-radius: 10px; box-sizing: border-box; font-size: 14px; }
.send { background: var(--btn-blue); color: #fff; border: 0; border-radius: 10px; padding: 0 24px; cursor: pointer; font-size: 14px; font-weight: 600; }
.send:disabled { background: var(--btn-blue); }
.error { color: #d33; font-size: 12px; margin-top: 8px; }
</style>
