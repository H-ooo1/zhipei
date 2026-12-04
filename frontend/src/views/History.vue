<template>
  <div class="hist">
    <div class="card">
      <div class="head">
        <h2>交易记录</h2>
        <span class="tip">订单与成交全留痕：拦截/警示/放行都如实展示</span>
      </div>
      <p v-if="loading" class="empty">加载中…</p>
      <p v-else-if="!rows.length" class="empty">暂无交易记录——去「模拟交易」下一单吧</p>
      <table v-else>
        <thead>
          <tr>
            <th>时间</th><th>标的</th><th>方向</th><th>手数/股数</th><th>成交价</th>
            <th>金额</th><th>佣金</th><th>实现盈亏</th><th>适配结果</th><th>备注/复盘</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="r in rows" :key="r.order_id">
            <td class="muted">{{ r.time }}</td>
            <td><b>{{ r.code }}</b> {{ r.name }}</td>
            <td>
              <span class="dir" :class="r.direction">{{ r.direction === 'buy' ? '买入' : '卖出' }}</span>
            </td>
            <td>{{ r.direction === 'buy' ? (r.lots ?? '—') + ' 手' : r.quantity != null ? r.quantity + ' 股' : '—' }}</td>
            <td>{{ r.price ?? '—' }}</td>
            <td>¥{{ fmt(r.amount) }}</td>
            <td class="erosion">¥{{ fmt(r.commission) }}</td>
            <td :class="pnlCls(r.realized_pnl)">{{ r.realized_pnl != null ? '¥' + fmt(r.realized_pnl) : '—' }}</td>
            <td>
              <span class="dec" :class="'d-' + r.decision">{{ decText(r) }}</span>
            </td>
            <td class="note-cell">
              <span v-if="r.note" class="note-txt">📝 {{ r.note }}</span>
              <button v-else-if="r.direction === 'sell'" class="review-btn" @click="askReview(r)">
                {{ reviewLoading === r.order_id ? '生成中…' : '🤖 AI 复盘' }}
              </button>
              <span v-else class="muted">—</span>
              <p v-if="reviewResult[r.order_id]" class="review-pop">{{ reviewResult[r.order_id] }}</p>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import api from '../api'

const rows = ref([])
const reviewResult = reactive({})
const reviewLoading = ref(null)

async function askReview(r) {
  if (!r.trade_id) { reviewResult[r.order_id] = '该记录缺少成交编号，无法复盘。'; return }
  reviewLoading.value = r.order_id
  try {
    const { data } = await api.get(`/ai/sell-review/${r.trade_id}`)
    reviewResult[r.order_id] = data.review
  } catch {
    reviewResult[r.order_id] = '复盘生成失败，稍后再试。'
  }
  reviewLoading.value = null
}
const loading = ref(true)

function decText(r) {
  if (r.decision === 'block') return '⛔ 适配拦截'
  if (r.decision === 'warn') return r.status === 'filled' ? '⚠ 警示成交' : '⚠ 警示'
  if (r.decision === 'allow') return '✓ 放行成交'
  return r.status === 'filled' ? '成交' : r.status
}
function fmt(v) { return v == null ? '—' : Number(v).toLocaleString('zh-CN', { maximumFractionDigits: 2 }) }
function pnlCls(v) { return v == null ? '' : (v >= 0 ? 'up' : 'down') }

onMounted(async () => {
  try {
    const { data } = await api.get('/orders/history')
    rows.value = data
  } catch { /* 静默 */ }
  loading.value = false
})
</script>

<style scoped>
.card { background: var(--bg-card); border-radius: 12px; padding: 26px; box-shadow: var(--shadow-card); }
.head { display: flex; align-items: baseline; gap: 14px; margin-bottom: 16px; }
h2 { font-size: 18px; }
.tip { font-size: 12px; color: var(--text-3); }
.empty { color: var(--text-3); padding: 30px 0; text-align: center; }
table { width: 100%; border-collapse: collapse; font-size: 13px; }
th { text-align: left; padding: 8px 10px; color: var(--text-3); border-bottom: 1px solid var(--border); font-weight: 500; }
td { padding: 8px 10px; border-bottom: 1px dashed var(--border); font-variant-numeric: tabular-nums; }
.muted { color: var(--text-3); }
.dir { font-weight: 600; }
.dir.buy { color: var(--c-red); }
.dir.sell { color: var(--c-green); }
.erosion { color: var(--c-amber); }
.up { color: var(--c-red); }
.down { color: var(--c-green); }
.dec { font-size: 12px; white-space: nowrap; }
.d-allow { color: var(--c-green); }
.d-warn { color: var(--c-amber); }
.d-block { color: var(--c-red); }
.note-txt { font-size: 12px; }
.review-btn { background: var(--bg-subtle); border: 1px solid var(--border); border-radius: 6px;
  padding: 3px 8px; font-size: 12px; cursor: pointer; color: var(--text-1); }
.review-btn:hover { filter: brightness(1.12); transform: translateY(-1px); }
.review-btn:disabled { opacity: .5; }
.review-pop { margin-top: 6px; font-size: 12px; line-height: 1.6; color: var(--text-1);
  background: var(--bg-subtle); border-radius: 8px; padding: 8px 10px; max-width: 320px; white-space: pre-wrap; }
.muted { color: var(--text-3); }
.note-cell { max-width: 280px; }
</style>
