<template>
  <div class="card">
    <h2>模拟买入（适配检查试验场）</h2>
    <p class="tip">选择标的与金额，系统先做适当性检查：适配放行、超一级警示、超两级拦截并转人工复核。</p>

    <div class="form">
      <select v-model.number="productId">
        <option v-for="p in products" :key="p.id" :value="p.id">
          {{ p.code }} {{ p.name }}（{{ p.risk_label }}）
        </option>
      </select>
      <input v-model.number="amount" type="number" min="100" step="100" placeholder="金额（元）" />
      <button class="btn" @click="placeOrder">提交</button>
    </div>

    <div v-if="result" class="verdict" :class="result.decision">
      <p class="decision-line">
        判定：{{ { allow: '✅ 适配放行', warn: '⚠️ 超一级警示', block: '⛔ 拦截（转人工复核）' }[result.decision] }}
        <span class="rule">规则 {{ result.rule_id }} ｜ 您 {{ result.user_risk }} vs 产品 {{ result.product_risk }}</span>
      </p>
      <p class="reason">{{ result.reason }}</p>
    </div>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import axios from 'axios'

// TODO: 接登录后替换为真实 user_id
const DEMO_USER_ID = 1

const products = ref([])
const productId = ref(null)
const amount = ref(1000)
const result = ref(null)

onMounted(async () => {
  // TODO: 后端补 GET /api/products 后替换为接口数据
  products.value = [
    { id: 2, code: '511990', name: '华宝添益货币ETF', risk_label: 'R1' },
    { id: 1, code: '510300', name: '沪深300ETF', risk_label: 'R3' },
    { id: 3, code: '159915', name: '创业板ETF', risk_label: 'R4' },
    { id: 7, code: '600519', name: '贵州茅台', risk_label: 'R5' },
  ]
  productId.value = 1
})

async function placeOrder() {
  const { data } = await axios.post('/api/adaptation-check', {
    user_id: DEMO_USER_ID,
    product_id: productId.value,
    amount: amount.value,
  })
  result.value = data
}
</script>

<style scoped>
.card { background: #fff; border-radius: 12px; padding: 32px; box-shadow: 0 1px 4px rgba(0,0,0,.06); }
.tip { color: #5e6d82; font-size: 13px; margin: 8px 0 16px; }
.form { display: flex; gap: 12px; }
.form select, .form input { padding: 8px 12px; border: 1px solid #dcdfe6; border-radius: 8px; }
.btn { background: #1a56db; color: #fff; border: 0; padding: 8px 24px; border-radius: 8px; cursor: pointer; }
.verdict { margin-top: 20px; padding: 16px; border-radius: 8px; }
.verdict.allow { background: #f0f9eb; }
.verdict.warn { background: #fdf6ec; }
.verdict.block { background: #fef0f0; }
.decision-line { font-weight: 700; margin-bottom: 8px; }
.rule { font-weight: 400; font-size: 13px; color: #5e6d82; margin-left: 8px; }
.reason { font-size: 14px; line-height: 1.7; }
</style>
