<template>
  <div class="card">
    <div class="tabs">
      <button :class="{ active: side === 'buy' }" @click="side = 'buy'">买入</button>
      <button :class="{ active: side === 'sell' }" @click="side = 'sell'">卖出</button>
    </div>

    <template v-if="side === 'buy'">
      <h2>模拟买入（适配检查试验场）</h2>
      <p class="tip">选择标的与金额，系统先做适当性检查：适配放行、超一级警示、超两级拦截并转人工复核。</p>

      <div class="form">
        <select v-model.number="productId" :disabled="busy">
          <option v-for="p in products" :key="p.id" :value="p.id">
            {{ p.code }} {{ p.name }}（{{ p.risk_label }}）
          </option>
        </select>
        <input v-model.number="amount" type="number" min="100" step="100" placeholder="金额（元）" :disabled="busy" />
        <button class="btn" :disabled="busy" @click="placeOrder">{{ busy ? 'AI 分析中…(约20秒)' : '提交' }}</button>
      </div>

      <p v-if="error" class="submit-error">{{ error }}</p>

      <div v-if="result" class="verdict" :class="result.decision">
        <p class="decision-line">
          判定：{{ { allow: '✅ 适配放行', warn: '⚠️ 超一级警示', block: '⛔ 拦截（转人工复核）' }[result.decision] }}
          <span class="rule">规则 {{ result.rule_id }} ｜ 您 {{ result.user_risk }} vs 产品 {{ result.product_risk }}</span>
        </p>
        <p class="reason">{{ result.reason }}</p>
        <p v-if="result.commission > 0 || result.quantity > 0" class="fee">
          💰 已成交：{{ result.quantity }} 份 ｜ 佣金 <b>¥{{ result.commission }}</b>（含费成本 ¥{{ (result.amount + result.commission).toFixed(2) }}，可在「我的持仓」查看含费盈亏）
        </p>
        <div v-if="result.ai_explanation" class="ai-box">
          <p class="ai-title">
            🤖 AI 个性化说明
            <span class="badge" :class="result.ai_source">
              {{ result.ai_source === 'llm' ? '大模型生成' : '离线模板（AI 不可用自动降级）' }}
            </span>
          </p>
          <p class="ai-text">{{ result.ai_explanation }}</p>
        </div>
      </div>
    </template>

    <template v-else>
      <h2>卖出平仓</h2>
      <p class="tip">卖出是降低风险敞口，不做适配检查；但佣金照收——买卖双边都有成本，这是费用揭示的教育点。</p>

      <div class="form">
        <select v-model.number="sellProductId" :disabled="busy">
          <option v-for="p in myPositions" :key="p.position_id" :value="p.position_id">
            {{ p.code }} {{ p.name }} ｜ 持有 {{ p.quantity }} 份
          </option>
        </select>
        <input v-model.number="sellQty" type="number" min="0" step="1" placeholder="卖出份额" :disabled="busy" />
        <button class="btn sell" :disabled="busy || !myPositions.length" @click="doSell">
          {{ busy ? '处理中…' : '卖出' }}
        </button>
      </div>

      <p v-if="sellError" class="submit-error">{{ sellError }}</p>
      <div v-if="sellResult" class="verdict allow">
        <p class="decision-line">✅ {{ sellResult.message }}</p>
        <p class="fee">卖出市值 ¥{{ sellResult.sell_amount }} ｜ 佣金 ¥{{ sellResult.commission }} ｜ 实现盈亏 <b :class="sellResult.realized_pnl >= 0 ? 'up' : 'down'">¥{{ sellResult.realized_pnl }}</b>，可在「我的持仓」资产总览查看累计实现盈亏</p>
      </div>
      <p v-if="!myPositions.length && !sellLoading" class="submit-error">暂无持仓，请先买入。</p>
    </template>
  </div>
</template>

<script setup>
import { onMounted, ref, watch } from 'vue'
import api from '../api'

const side = ref('buy')
const products = ref([])
const productId = ref(null)
const amount = ref(1000)
const result = ref(null)
const busy = ref(false)
const error = ref('')

const myPositions = ref([])
const sellProductId = ref(null)
const sellQty = ref(null)
const sellResult = ref(null)
const sellError = ref('')
const sellLoading = ref(false)

onMounted(async () => {
  const { data } = await api.get('/products')
  products.value = data
  productId.value = data.length ? data[0].id : null
})

async function loadPositions() {
  sellLoading.value = true
  try {
    const { data } = await api.get('/positions')
    myPositions.value = data.filter((p) => p.quantity > 0)
    sellProductId.value = myPositions.value.length ? myPositions.value[0].position_id : null
  } finally {
    sellLoading.value = false
  }
}

async function doSell() {
  if (busy.value || !sellProductId.value || !sellQty.value) return
  busy.value = true
  sellError.value = ''
  sellResult.value = null
  try {
    const pos = myPositions.value.find((p) => p.position_id === sellProductId.value)
    const { data } = await api.post('/orders/sell', {
      product_id: pos?.product_id,
      quantity: sellQty.value,
    })
    sellResult.value = data
    sellQty.value = null
    await loadPositions()
  } catch (e) {
    sellError.value = e.response?.data?.detail || '网络异常，请重试'
  } finally {
    busy.value = false
  }
}

// 切到卖出页签时才拉持仓
watch(side, (v) => {
  if (v === 'sell' && !myPositions.value.length) loadPositions()
})

async function placeOrder() {  if (busy.value) return
  busy.value = true
  error.value = ''
  result.value = null
  try {
    const { data } = await api.post('/adaptation-check', {
      product_id: productId.value,
      amount: amount.value,
    })
    result.value = data
  } catch (e) {
    error.value = e.response?.data?.detail || '网络异常，请重试'
  } finally {
    busy.value = false
  }
}
</script>

<style scoped>
.card { background: #fff; border-radius: 12px; padding: 32px; box-shadow: 0 1px 4px rgba(0,0,0,.06); }
.tip { color: #5e6d82; font-size: 13px; margin: 8px 0 16px; }
.form { display: flex; gap: 12px; }
.form select, .form input { padding: 8px 12px; border: 1px solid #dcdfe6; border-radius: 8px; }
.btn { background: #1a56db; color: #fff; border: 0; padding: 8px 24px; border-radius: 8px; cursor: pointer; }
.btn:disabled { background: #5a7fd6; cursor: wait; }
.btn.sell { background: #d9534f; }
.tabs { display: flex; gap: 8px; margin-bottom: 16px; }
.tabs button { border: 1px solid #dcdfe6; background: #fff; color: #5e6d82; padding: 7px 28px; border-radius: 8px; cursor: pointer; font-size: 14px; }
.tabs button.active { background: #1a56db; border-color: #1a56db; color: #fff; font-weight: 600; }
.up { color: #d9534f; font-weight: 600; }
.down { color: #21a05a; font-weight: 600; }
.submit-error { margin-top: 14px; color: #d33; font-size: 13px; }
.verdict { margin-top: 20px; padding: 16px; border-radius: 8px; }
.verdict.allow { background: #f0f9eb; }
.verdict.warn { background: #fdf6ec; }
.verdict.block { background: #fef0f0; }
.decision-line { font-weight: 700; margin-bottom: 8px; }
.rule { font-weight: 400; font-size: 13px; color: #5e6d82; margin-left: 8px; }
.reason { font-size: 14px; line-height: 1.7; }
.fee { margin-top: 8px; font-size: 13px; color: #5e6d82; }
.ai-box { margin-top: 12px; padding: 12px 14px; background: rgba(255,255,255,.7); border-left: 3px solid #1a56db; border-radius: 6px; }
.ai-title { font-weight: 700; font-size: 14px; margin-bottom: 6px; }
.badge { font-weight: 400; font-size: 12px; padding: 2px 8px; border-radius: 10px; margin-left: 8px; background: #e8f0fe; color: #1a56db; }
.badge.offline_template { background: #fdf6ec; color: #b8860b; }
.ai-text { font-size: 14px; line-height: 1.8; }
</style>
