<template>
  <div class="card">
    <h2>资产总览</h2>
    <div v-if="summary" class="cards">
      <div class="stat">
        <p class="label">持仓市值</p>
        <p class="value">¥{{ summary.total_market_value.toFixed(2) }}</p>
      </div>
      <div class="stat">
        <p class="label">投入本金</p>
        <p class="value">¥{{ summary.total_principal.toFixed(2) }}</p>
      </div>
      <div class="stat">
        <p class="label">浮动盈亏</p>
        <p class="value" :class="pnlClass(summary.unrealized_pnl)">¥{{ summary.unrealized_pnl.toFixed(2) }}</p>
        <p class="sub">扣全部佣金后 ¥{{ summary.unrealized_pnl_in_fee.toFixed(2) }}</p>
      </div>
      <div class="stat">
        <p class="label">已实现盈亏</p>
        <p class="value" :class="pnlClass(summary.realized_pnl)">¥{{ summary.realized_pnl.toFixed(2) }}</p>
        <p class="sub">卖出平仓后落袋的部分</p>
      </div>
      <div class="stat">
        <p class="label">累计佣金</p>
        <p class="value erosion">¥{{ summary.total_commission.toFixed(2) }}</p>
        <p class="sub">被费用吃掉的部分</p>
      </div>
      <div class="stat">
        <p class="label">总盈亏</p>
        <p class="value" :class="pnlClass(summary.total_pnl)">¥{{ summary.total_pnl.toFixed(2) }}</p>
        <p class="sub">浮动 + 已实现 − 全部费用</p>
      </div>
    </div>

    <h2 class="section">我的持仓（费用揭示）</h2>
    <p class="tip">
      同一笔投资的盈亏，扣不扣佣金是不一样的——这就是"费用揭示"：
      佣金会真实地吃掉收益，尤其是频繁交易时。
    </p>

    <p v-if="error" class="error">{{ error }}</p>
    <p v-else-if="!positions.length" class="empty">暂无持仓，去「模拟交易」买入一笔试试。</p>

    <table v-else>
      <thead>
        <tr>
          <th>产品</th><th>份额</th><th>本金(不含费)</th><th>累计佣金</th>
          <th>最新价</th><th>市值</th><th>不含费盈亏</th><th>含费盈亏</th><th>费用侵蚀</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="p in positions" :key="p.position_id">
          <td>{{ p.code }} {{ p.name }}<span class="tag">{{ p.risk_label }}</span></td>
          <td>{{ p.quantity }}</td>
          <td>¥{{ p.principal.toFixed(2) }}</td>
          <td>¥{{ p.commission_paid.toFixed(2) }}</td>
          <td>{{ p.latest_price }}</td>
          <td>¥{{ p.market_value.toFixed(2) }}</td>
          <td :class="pnlClass(p.pnl_ex_fee)">¥{{ p.pnl_ex_fee.toFixed(2) }}</td>
          <td :class="pnlClass(p.pnl_in_fee)">¥{{ p.pnl_in_fee.toFixed(2) }}</td>
          <td class="erosion">-¥{{ (p.commission_paid).toFixed(2) }}</td>
        </tr>
      </tbody>
    </table>

    <p class="note">风险提示：以上为模拟盘数据，价格取自系统内模拟价，不构成任何投资建议。</p>

    <h2 class="quant-title">产品风险画像（真实历史行情量化计算）</h2>
    <p class="tip">
      指标含义：年化收益=持有一年预期收益；年化波动=收益波动幅度（越大越刺激）；
      最大回撤=历史最惨时从高点跌下来的幅度；夏普=每承担一单位风险换来的超额收益（越高越好）。
    </p>
    <p v-if="quantError" class="error">{{ quantError }}</p>
    <table v-else-if="quant.length">
      <thead>
        <tr>
          <th>产品</th><th>走势</th><th>等级</th><th>年化收益</th><th>年化波动</th>
          <th>最大回撤</th><th>夏普比率</th><th>数据源</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="q in quant" :key="q.id">
          <td>{{ q.code }} {{ q.name }}</td>
          <td>
            <svg v-if="q.spark && q.spark.length > 1" width="90" height="24" :viewBox="'0 0 90 24'">
              <polyline :points="sparkPoints(q.spark)" fill="none"
                        :stroke="q.spark[q.spark.length-1] >= q.spark[0] ? '#d9534f' : '#21a05a'" stroke-width="1.5"/>
            </svg>
            <span v-else>—</span>
          </td>
          <td><span class="tag">{{ q.risk_label }}</span></td>
          <td :class="pctClass(q.annual_return)">{{ pct(q.annual_return) }}</td>
          <td>{{ pct(q.annual_vol) }}</td>
          <td class="down">{{ pct(-q.max_drawdown) }}</td>
          <td :class="q.sharpe >= 1 ? 'up' : 'flat'">{{ q.sharpe }}</td>
          <td class="src">{{ q.data_source.startsWith('akshare') ? '真实行情' : '模拟(降级)' }}</td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import api from '../api'

const positions = ref([])
const error = ref('')
const quant = ref([])
const quantError = ref('')
const summary = ref(null)

function sparkPoints(arr) {
  const min = Math.min(...arr)
  const max = Math.max(...arr)
  const range = max - min || 1
  return arr.map((v, i) =>
    `${(i / (arr.length - 1) * 88 + 1).toFixed(1)},${(22 - (v - min) / range * 20).toFixed(1)}`
  ).join(' ')
}

function pct(v) {
  return (v * 100).toFixed(1) + '%'
}
function pctClass(v) {
  return v > 0 ? 'up' : v < 0 ? 'down' : 'flat'
}
function pnlClass(v) {
  return v > 0 ? 'up' : v < 0 ? 'down' : 'flat'
}

onMounted(async () => {
  try {
    const { data } = await api.get('/positions')
    positions.value = data
  } catch (e) {
    error.value = e.response?.data?.detail || '加载失败，请刷新重试'
  }
  try {
    const { data } = await api.get('/portfolio/summary')
    summary.value = data
  } catch {
    /* 仪表盘失败不阻塞持仓展示 */
  }
  try {
    const { data } = await api.get('/quant/overview')
    quant.value = data
  } catch {
    quantError.value = '量化指标加载失败，请刷新重试'
  }
})
</script>

<style scoped>
.card { background: #fff; border-radius: 12px; padding: 28px; box-shadow: 0 1px 4px rgba(0,0,0,.06); }
.tip { color: #5e6d82; font-size: 13px; margin: 8px 0 16px; line-height: 1.7; }
.empty { color: #8492a6; font-size: 14px; padding: 12px 0; }
.error { color: #d33; font-size: 13px; }
table { width: 100%; border-collapse: collapse; font-size: 13px; }
th, td { text-align: left; padding: 9px 10px; border-bottom: 1px solid #eef1f5; white-space: nowrap; }
th { color: #5e6d82; font-weight: 600; }
.tag { margin-left: 6px; font-size: 11px; background: #e8f0fe; color: #1a56db; border-radius: 8px; padding: 1px 6px; }
.up { color: #d9534f; font-weight: 600; }
.down { color: #21a05a; font-weight: 600; }
.flat { color: #8492a6; }
.erosion { color: #b8860b; }
.note { margin-top: 14px; font-size: 12px; color: #8492a6; }
.quant-title { margin-top: 32px; }
.section { margin-top: 28px; }
.src { color: #8492a6; font-size: 12px; }
.cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px; margin: 12px 0 8px; }
.stat { background: #f7f9fc; border: 1px solid #e4e8ef; border-radius: 10px; padding: 12px 14px; }
.stat .label { font-size: 12px; color: #5e6d82; }
.stat .value { font-size: 17px; font-weight: 700; margin-top: 4px; }
.stat .sub { font-size: 11px; color: #8492a6; margin-top: 2px; }
.erosion { color: #b8860b; }
.src { color: #8492a6; font-size: 12px; }
</style>
