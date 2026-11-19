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
        <p class="label">累计费用</p>
        <p class="value erosion">¥{{ summary.total_fee.toFixed(2) }}</p>
        <p class="sub">佣金 ¥{{ summary.total_commission.toFixed(2) }} + 管理费 ¥{{ summary.total_management_fee.toFixed(2) }}</p>
      </div>
      <div class="stat">
        <p class="label">总盈亏</p>
        <p class="value" :class="pnlClass(summary.total_pnl)">¥{{ summary.total_pnl.toFixed(2) }}</p>
        <p class="sub">浮动 + 已实现 − 全部费用</p>
      </div>
    </div>

    <h2 class="section">我的持仓（费用揭示）</h2>
    <p class="tip">
      同一笔投资的盈亏，扣不扣费用是不一样的——这就是"费用揭示"：
      佣金按每笔交易收取，管理费按持有天数计提（年化费率 ÷ 244 × 持有天数），
      持有越久、费用侵蚀越明显。
    </p>

    <p v-if="error" class="error">{{ error }}</p>
    <p v-else-if="!positions.length" class="empty">暂无持仓，去「模拟交易」买入一笔试试。</p>

    <!-- 风险敞口总览：持仓持续适配监控 -->
    <div v-if="positions.length" class="exposure">
      <div class="exp-item">
        <span class="exp-k">我的等级</span>
        <b class="exp-badge">{{ stats.user_level ? 'C' + stats.user_level : '未测评' }}</b>
      </div>
      <div class="exp-item">
        <span class="exp-k">适配正常</span><b class="ok-c">{{ fitCount.ok }} 笔</b>
      </div>
      <div class="exp-item">
        <span class="exp-k">超一级 ⚠</span><b class="warn-c">{{ fitCount.warn }} 笔</b>
      </div>
      <div class="exp-item">
        <span class="exp-k">超两级 ⛔</span><b class="block-c">{{ fitCount.block }} 笔</b>
      </div>
      <div class="exp-item">
        <span class="exp-k">风险等级分布</span>
        <b class="dist">R{{ distStr }}</b>
      </div>
      <p class="exp-note" v-if="fitCount.warn + fitCount.block > 0">
        ⚠ 存在 {{ fitCount.warn + fitCount.block }} 笔超出当前承受能力的持仓（买入时等级可能不同），建议关注风险敞口。
      </p>
      <p class="exp-note" v-else>✓ 全部持仓与当前风险等级适配。</p>
    </div>

    <table v-else>
      <thead>
        <tr>
          <th>产品</th><th>股数</th><th>适配</th><th>本金(不含费)</th><th>佣金</th><th>管理费</th>
          <th>最新价</th><th>市值</th><th>不含费盈亏</th><th>含费盈亏</th><th>总费用</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="p in positions" :key="p.position_id" class="stock-row"
            :title="'点击查看 ' + p.name + ' 详情'" @click="viewStock(p.product_id)">
          <td>{{ p.code }} {{ p.name }}<span class="tag">{{ p.risk_label }}</span></td>
          <td>{{ p.quantity }}</td>
          <td><span class="fit" :class="p.fit_status">{{ fitText(p.fit_status) }}</span></td>
          <td>{{ p.quantity }}</td>
          <td>¥{{ p.principal.toFixed(2) }}</td>
          <td>¥{{ p.commission_paid.toFixed(2) }}</td>
          <td class="erosion">¥{{ p.management_fee.toFixed(2) }}</td>
          <td>{{ p.latest_price }}</td>
          <td>¥{{ p.market_value.toFixed(2) }}</td>
          <td :class="pnlClass(p.pnl_ex_fee)">¥{{ p.pnl_ex_fee.toFixed(2) }}</td>
          <td :class="pnlClass(p.pnl_in_fee)">¥{{ p.pnl_in_fee.toFixed(2) }}</td>
          <td class="erosion">¥{{ p.total_fee.toFixed(2) }}</td>
        </tr>
      </tbody>
    </table>

    <p class="note">
      风险提示：以上为模拟盘数据，价格取自系统内模拟价，不构成任何投资建议。
      想看标的风险画像（年化/波动/回撤/夏普）？去「<RouterLink to="/quant">风险画像</RouterLink>」页搜索或加入自选。
    </p>

  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import api from '../api'

const positions = ref([])
const error = ref('')
const summary = ref(null)

function pnlClass(v) {
  return v > 0 ? 'up' : v < 0 ? 'down' : 'flat'
}

const stats = ref({ user_level: null })
const fitCount = computed(() => {
  const c = { ok: 0, warn: 0, block: 0 }
  for (const p of positions.value) c[p.fit_status] = (c[p.fit_status] || 0) + 1
  return c
})
const distStr = computed(() => {
  const levels = [...new Set(positions.value.map((p) => p.product_risk_level).filter(Boolean))].sort()
  return levels.join('/R') || '—'
})
function fitText(st) {
  return { ok: '适配 ✓', warn: '超一级 ⚠', block: '超两级 ⛔', unknown: '—' }[st] || '—'
}

onMounted(async () => {
  try {
    const { data } = await api.get('/positions')
    positions.value = data
  } catch (e) {
    error.value = e.response?.data?.detail || '加载失败，请刷新重试'
  }
  try {
    const { data: st } = await api.get('/adaptation/stats')
    stats.value = st
    const { data } = await api.get('/portfolio/summary')
    summary.value = data
  } catch {
    /* 仪表盘失败不阻塞持仓展示 */
  }
})
</script>

<style scoped>
.card { background: var(--bg-card); border-radius: 12px; padding: 28px; box-shadow: var(--shadow-card); }
.tip { color: var(--text-2); font-size: 13px; margin: 8px 0 16px; line-height: 1.7; }
.empty { color: var(--text-3); font-size: 14px; padding: 12px 0; }
.error { color: #d33; font-size: 13px; }
table { width: 100%; border-collapse: collapse; font-size: 13px; }
th, td { text-align: left; padding: 9px 10px; border-bottom: 1px solid var(--border); white-space: nowrap; }
th { color: var(--text-2); font-weight: 600; }
.tag { margin-left: 6px; font-size: 11px; background: var(--tint-blue); color: var(--c-blue); border-radius: 8px; padding: 1px 6px; }
.up { color: var(--c-red); font-weight: 600; }
.down { color: var(--c-green); font-weight: 600; }
.flat { color: var(--text-3); }
.erosion { color: var(--c-amber); }
.exposure { display: flex; flex-wrap: wrap; gap: 10px 26px; align-items: center; background: var(--tint-blue);
  border: 1px solid var(--border); border-radius: 12px; padding: 12px 18px; margin-bottom: 14px; }
.exp-item { display: flex; flex-direction: column; gap: 2px; }
.exp-k { font-size: 11px; color: var(--text-3); }
.exp-badge { font-size: 16px; color: var(--c-blue); }
.ok-c { color: var(--c-green); }
.warn-c { color: var(--c-amber); }
.block-c { color: var(--c-red); }
.dist { font-size: 14px; }
.exp-note { flex-basis: 100%; font-size: 12px; color: var(--text-2); margin: 0; }
.fit { font-size: 12px; font-weight: 600; white-space: nowrap; }
.fit.ok { color: var(--c-green); }
.fit.warn { color: var(--c-amber); }
.fit.block { color: var(--c-red); }
.stock-row { cursor: pointer; }
.stock-row:hover { background: var(--tint-blue); }
.note { margin-top: 14px; font-size: 12px; color: var(--text-3); }
.quant-title { margin-top: 32px; }
.section { margin-top: 28px; }
.src { color: var(--text-3); font-size: 12px; }
.cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px; margin: 12px 0 8px; }
.stat { background: var(--bg-subtle); border: 1px solid var(--border); border-radius: 10px; padding: 12px 14px; }
.stat .label { font-size: 12px; color: var(--text-2); }
.stat .value { font-size: 17px; font-weight: 700; margin-top: 4px; }
.stat .sub { font-size: 11px; color: var(--text-3); margin-top: 2px; }
.erosion { color: var(--c-amber); }
.exposure { display: flex; flex-wrap: wrap; gap: 10px 26px; align-items: center; background: var(--tint-blue);
  border: 1px solid var(--border); border-radius: 12px; padding: 12px 18px; margin-bottom: 14px; }
.exp-item { display: flex; flex-direction: column; gap: 2px; }
.exp-k { font-size: 11px; color: var(--text-3); }
.exp-badge { font-size: 16px; color: var(--c-blue); }
.ok-c { color: var(--c-green); }
.warn-c { color: var(--c-amber); }
.block-c { color: var(--c-red); }
.dist { font-size: 14px; }
.exp-note { flex-basis: 100%; font-size: 12px; color: var(--text-2); margin: 0; }
.fit { font-size: 12px; font-weight: 600; white-space: nowrap; }
.fit.ok { color: var(--c-green); }
.fit.warn { color: var(--c-amber); }
.fit.block { color: var(--c-red); }
.stock-row { cursor: pointer; }
.stock-row:hover { background: var(--tint-blue); }
.src { color: var(--text-3); font-size: 12px; }
</style>
