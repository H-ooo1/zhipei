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

    <div v-if="loading" class="sk-wrap">
      <div class="skeleton skeleton-line" style="width: 30%"></div>
      <div class="skeleton skeleton-card"></div>
      <div class="skeleton skeleton-card"></div>
    </div>
    <div v-if="diag" class="diag-card">
      <p class="diag-t">🤖 AI 持仓体检 <span class="diag-src">{{ diagSource === 'ai' ? 'AI 生成' : '离线模板' }}</span></p>
      <p class="diag-body">{{ diag }}</p>
    </div>
    <p v-else-if="error" class="error">{{ error }}</p>
    <p v-else-if="!positions.length" class="empty">暂无持仓，去「模拟交易」买入一笔试试。</p>

    <!-- 风险敞口总览：持仓持续适配监控 -->
    <div v-if="positions.length" class="exposure">
      <div class="exp-item">
        <span class="exp-k">我的等级</span>
        <b class="exp-badge">{{ stats.user_level ? 'C' + stats.user_level : '未测评' }}</b>
      </div>
      <div class="exp-item">
        <span class="exp-k">可用资金</span>
        <b class="exp-money">¥{{ fmtN(stats.balance ?? 1000000) }}</b>
        <span class="exp-sub">初始 100 万</span>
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

    <!-- 收益曲线 -->
    <div v-if="curve.length" class="curve-card">
      <div class="cc-head">
        <p class="cc-title">📈 账户收益曲线 <span class="muted">（按成交回放 + 日K收盘价回算）</span></p>
        <span class="cc-legend"><i class="dot value"></i>账户净值 <i class="dot inv"></i>累计净投入</span>
      </div>
      <svg viewBox="0 0 1000 220" width="100%" height="220" preserveAspectRatio="none" class="curve-svg">
        <polyline :points="invLine" fill="none" stroke="var(--text-3)" stroke-width="1.5" stroke-dasharray="4 3" />
        <polygon :points="valArea" fill="var(--tint-blue)" />
        <polyline v-if="benchLine" :points="benchLine" fill="none" stroke="#e3b341" stroke-width="1.5" stroke-dasharray="2 3" opacity="0.8" />
        <polyline :points="valLine" fill="none" stroke="var(--c-blue)" stroke-width="2.5" />
      </svg>
      <div class="cc-foot">
        <span style="color: #e3b341">- - 沪深300基准（归一化）</span>
        <span class="asof">📅 数据截至 {{ curveAsOf || '—' }}</span>
        <span>最新净值 ¥{{ fmtN(curve.at(-1)?.value) }}</span>
        <button class="diag-btn" :disabled="diagLoading" @click="runDiagnosis">
          {{ diagLoading ? 'AI 体检中…' : '🤖 AI 持仓体检' }}
        </button>
        <span>累计净投入 ¥{{ fmtN(curve.at(-1)?.net_invest) }}</span>
        <span :class="lastPnl >= 0 ? 'up' : 'down'">累计盈亏 {{ lastPnl >= 0 ? '+' : '' }}¥{{ fmtN(lastPnl) }}</span>
        <span class="rate" :class="lastPnl >= 0 ? 'up' : 'down'">
          收益率 {{ lastPnl >= 0 ? '+' : '' }}{{ lastPnlRate }}%
        </span>
      </div>
    </div>

    <!-- AI 月报 -->
    <div class="monthly-card">
      <div class="mc-head">
        <p class="cc-title">🤖 AI 持仓月报</p>
        <button class="mini" :disabled="mLoading" @click="genMonthly">
          {{ mLoading ? 'AI 分析中…（约20秒）' : monthly.report ? '重新生成' : '生成本月报告' }}
        </button>
      </div>
      <p v-if="mError" class="m-err">{{ mError }}</p>
      <p v-else-if="!monthly.report" class="m-empty">基于本月交易频率、风险适配状态与费用侵蚀，AI 生成的行为分析月报。</p>
      <template v-else>
        <p class="m-src">来源：{{ monthly.source === 'ai' ? '大模型生成' : '规则模板（AI 服务降级）' }}<span v-if="monthly.cached"> · 本月已缓存</span></p>
        <p class="m-body">{{ monthly.report }}</p>
        <p class="m-ctx" v-if="monthly.ctx">买入 {{ monthly.ctx['本月买入笔数'] }} 笔 / 卖出 {{ monthly.ctx['本月卖出笔数'] }} 笔 / 佣金 ¥{{ monthly.ctx['本月佣金合计'] }}</p>
        <div v-if="aiPop" class="ai-pop-mask" @click.self="aiPop = null">
    <div class="ai-pop-card">
      <div class="ai-pop-head">
        <b>🤖 AI 多维分析 · {{ aiPop.name }}</b>
        <button class="ai-pop-close" @click="aiPop = null">×</button>
      </div>
      <p v-if="aiPop.loading" class="ai-pop-body">AI 分析中，约 5~15 秒…</p>
      <template v-else>
        <p class="ai-pop-body">{{ aiPop.text }}</p>
        <p class="ai-pop-src">{{ aiPop.source === 'ai' ? 'AI 生成 · 仅供参考，不构成投资建议' : '离线模板' }}</p>
      </template>
    </div>
  </div>
</template>
    </div>

    <div class="tbl-head">
      <p class="tbl-title">当前持仓</p>
      <button class="mini" @click="exportCsv">⬇ 导出 CSV</button>
    </div>
    <table v-if="positions.length">
      <thead>
        <tr>
          <th>产品</th><th>股数</th><th>适配</th><th>本金(不含费)</th><th>佣金</th><th>管理费</th>
          <th>最新价</th><th>市值</th><th>不含费盈亏</th><th>含费盈亏</th><th>总费用</th>
        </tr>
      <th>操作</th>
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
            <td><button class="flatten" @click="flatten(p)">清仓</button></td>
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
import { computed, onMounted, reactive, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { useRouter } from 'vue-router'

const aiPop = ref(null)

async function openAiPop(p) {
  aiPop.value = { name: `${p.code} ${p.name}`, loading: true, text: '', source: '' }
  try {
    const { data } = await api.get(`/ai/kline-reading/${p.product_id}`)
    aiPop.value.text = data.reading || '暂无分析内容'
    aiPop.value.source = data.source || 'ai'
  } catch {
    aiPop.value.text = '分析生成失败，稍后再试。'
    aiPop.value.source = 'error'
  }
}

const router = useRouter()
import api from '../api'

const positions = ref([])
const loading = ref(true)
const error = ref('')

function viewStock(pid) {
  router.push({ path: '/quant', query: { pid } })
}
const summary = ref(null)

function pnlClass(v) {
  return v > 0 ? 'up' : v < 0 ? 'down' : 'flat'
}

const stats = ref({ user_level: null })
const curve = ref([])
const benchmark = ref([])
const curveAsOf = ref('')
const monthly = reactive({ report: null, source: '', cached: false, ctx: null })
const mLoading = ref(false)
const mError = ref('')

const valLine = computed(() => {
  const pts = curve.value
  if (pts.length < 2) return ''
  const vals = pts.flatMap((p) => [p.value, p.net_invest])
  const min = Math.min(...vals)
  const max = Math.max(...vals)
  const range = max - min || 1
  return pts.map((p, i) => `${(i / (pts.length - 1)) * 990 + 5},${(10 + (1 - (p.value - min) / range) * 190).toFixed(1)}`).join(' ')
})
const invLine = computed(() => {
  const pts = curve.value
  if (pts.length < 2) return ''
  const vals = pts.flatMap((p) => [p.value, p.net_invest])
  const min = Math.min(...vals)
  const max = Math.max(...vals)
  const range = max - min || 1
  return pts.map((p, i) => `${(i / (pts.length - 1)) * 990 + 5},${(10 + (1 - (p.net_invest - min) / range) * 190).toFixed(1)}`).join(' ')
})
const valArea = computed(() => valLine.value ? valLine.value + ` 995,210 5,210` : '')
const benchLine = computed(() => {
  const pts = curve.value
  if (pts.length < 2 || !benchmark.value.length) return ''
  const vals = pts.flatMap((p) => [p.value, p.net_invest])
  const min = Math.min(...vals)
  const max = Math.max(...vals)
  const range = max - min || 1
  const byDate = {}
  benchmark.value.forEach((b) => { byDate[b.date] = b.index })
  const startIdx = byDate[pts[0].date] || 100
  const out = []
  pts.forEach((p, i) => {
    if (p.date in byDate) {
      const norm = startIdx ? (byDate[p.date] / startIdx) * 100 : 100
      out.push(`${(i / (pts.length - 1)) * 990 + 5},${(10 + (1 - (norm - min) / range) * 190).toFixed(1)}`)
    }
  })
  return out.join(' ')
})
const diag = ref('')
const diagSource = ref('')
const diagLoading = ref(false)

async function runDiagnosis() {
  diagLoading.value = true
  diag.value = ''
  try {
    const { data } = await api.post('/ai/portfolio-diagnosis')
    diag.value = data.diagnosis
    diagSource.value = data.source
  } catch { diag.value = '诊断生成失败，稍后再试。' }
  diagLoading.value = false
}
const lastPnl = computed(() => curve.value.at(-1)?.pnl ?? 0)
const lastPnlRate = computed(() => {
  const last = curve.value.at(-1)
  if (!last || !last.net_invest) return 0
  return ((last.pnl / last.net_invest) * 100).toFixed(2)
})
function fmtN(v) { return v == null ? '—' : Number(v).toLocaleString('zh-CN', { maximumFractionDigits: 2 }) }

async function genMonthly() {
  mLoading.value = true
  mError.value = ''
  try {
    const { data } = await api.get('/ai/monthly-report')
    if (!data.available) mError.value = data.message || '本月暂无数据'
    else Object.assign(monthly, data)
  } catch { mError.value = '生成失败，请重试' }
  mLoading.value = false
}

async function flatten(p) {
  if (!confirm(`清仓 ${p.code} ${p.name}（${p.quantity} 股）？卖出将按最新价成交并扣佣金。`)) return
  try {
    const { data } = await api.post('/sell', { product_id: p.product_id, shares: p.quantity })
    alert(data.message + `｜回款后可用资金 ¥${data.balance}`)
    await load()
  } catch { /* 静默 */ }
}

function exportCsv() {
  const head = '代码,名称,股数,适配,本金,佣金,管理费,最新价,市值,不含费盈亏,含费盈亏,总费用'
  const lines = positions.value.map((p) =>
    [p.code, p.name, p.quantity, fitText(p.fit_status), p.principal, p.commission_paid,
     p.management_fee, p.latest_price, p.market_value, p.pnl_ex_fee, p.pnl_in_fee, p.total_fee].join(','))
  const blob = new Blob(['\ufeff' + head + '\n' + lines.join('\n')], { type: 'text/csv;charset=utf-8' })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = '持仓导出.csv'
  a.click()
  URL.revokeObjectURL(a.href)
}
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
    try {
      const { data: cv } = await api.get('/portfolio/curve')
      if (cv.available) { curve.value = cv.points; benchmark.value = cv.benchmark || []; curveAsOf.value = cv.as_of || '' }
    } catch { /* 曲线为增强项 */ }
    const { data } = await api.get('/portfolio/summary')
    summary.value = data
    loading.value = false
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
th, td { text-align: left; padding: 8px 10px; border-bottom: 1px solid var(--border); white-space: nowrap; }
td { font-variant-numeric: tabular-nums; }
th { color: var(--text-2); font-weight: 600; }
.tag { margin-left: 6px; font-size: 11px; background: var(--tint-blue); color: var(--c-blue); border-radius: 8px; padding: 1px 6px; }
.up { color: var(--c-red); font-weight: 600; }
.down { color: var(--c-green); font-weight: 600; }
.flat { color: var(--text-3); }
.erosion { color: var(--c-amber); }
.curve-card .rate { font-size: 16px; font-weight: 800; }
.curve-card { background: var(--bg-card); border-radius: 12px; padding: 18px 20px; box-shadow: var(--shadow-card); margin-bottom: 14px; }
.cc-head { display: flex; justify-content: space-between; align-items: baseline; }
.cc-title { font-size: 15px; font-weight: 700; }
.cc-title .muted { font-size: 11px; color: var(--text-3); font-weight: 400; }
.cc-legend { font-size: 11px; color: var(--text-3); }
.cc-legend .dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin: 0 4px 0 10px; }
.dot.value { background: var(--c-blue); }
.dot.inv { background: var(--text-3); }
.curve-svg { margin: 10px 0 6px; }
.cc-foot { display: flex; gap: 24px; font-size: 13px; color: var(--text-2); font-variant-numeric: tabular-nums; }
.cc-foot .up { color: var(--c-red); }
.cc-foot .down { color: var(--c-green); }
.monthly-card { background: var(--bg-card); border-radius: 12px; padding: 18px 20px; box-shadow: var(--shadow-card); margin-bottom: 14px; }
.mc-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; }
.mini { background: var(--bg-subtle); border: 1px solid var(--border); border-radius: 8px; padding: 6px 14px; cursor: pointer; font-size: 13px; color: var(--text-1); }
.mini:disabled { opacity: .5; cursor: wait; }
.m-err, .m-empty { font-size: 13px; color: var(--text-3); }
.m-src { font-size: 11px; color: var(--text-3); margin-bottom: 6px; }
.m-body { font-size: 14px; line-height: 1.9; white-space: pre-wrap; }
.m-ctx { font-size: 12px; color: var(--text-3); margin-top: 10px; }
.tbl-head { display: flex; justify-content: space-between; align-items: center; margin: 4px 0 8px; }
.tbl-title { font-size: 15px; font-weight: 700; }
.exposure { display: flex; flex-wrap: wrap; gap: 10px 26px; align-items: center; background: var(--tint-blue);
  border: 1px solid var(--border); border-radius: 12px; padding: 12px 18px; margin-bottom: 14px; }
.exp-item { display: flex; flex-direction: column; gap: 2px; }
.exp-k { font-size: 11px; color: var(--text-3); }
.exp-money { font-size: 16px; font-weight: 700; color: var(--c-blue); font-variant-numeric: tabular-nums; }
.exp-sub { font-size: 11px; color: var(--text-3); margin-left: 6px; }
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
.stat .value { font-size: 16px; font-weight: 700; margin-top: 4px; }
.stat .sub { font-size: 11px; color: var(--text-3); margin-top: 2px; }
.erosion { color: var(--c-amber); }
.curve-card { background: var(--bg-card); border-radius: 12px; padding: 18px 20px; box-shadow: var(--shadow-card); margin-bottom: 14px; }
.cc-head { display: flex; justify-content: space-between; align-items: baseline; }
.cc-title { font-size: 15px; font-weight: 700; }
.cc-title .muted { font-size: 11px; color: var(--text-3); font-weight: 400; }
.cc-legend { font-size: 11px; color: var(--text-3); }
.cc-legend .dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin: 0 4px 0 10px; }
.dot.value { background: var(--c-blue); }
.dot.inv { background: var(--text-3); }
.curve-svg { margin: 10px 0 6px; }
.cc-foot { display: flex; gap: 24px; font-size: 13px; color: var(--text-2); font-variant-numeric: tabular-nums; }
.cc-foot .up { color: var(--c-red); }
.cc-foot .down { color: var(--c-green); }
.monthly-card { background: var(--bg-card); border-radius: 12px; padding: 18px 20px; box-shadow: var(--shadow-card); margin-bottom: 14px; }
.mc-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; }
.mini { background: var(--bg-subtle); border: 1px solid var(--border); border-radius: 8px; padding: 6px 14px; cursor: pointer; font-size: 13px; color: var(--text-1); }
.mini:disabled { opacity: .5; cursor: wait; }
.m-err, .m-empty { font-size: 13px; color: var(--text-3); }
.m-src { font-size: 11px; color: var(--text-3); margin-bottom: 6px; }
.m-body { font-size: 14px; line-height: 1.9; white-space: pre-wrap; }
.m-ctx { font-size: 12px; color: var(--text-3); margin-top: 10px; }
.tbl-head { display: flex; justify-content: space-between; align-items: center; margin: 4px 0 8px; }
.tbl-title { font-size: 15px; font-weight: 700; }
.exposure { display: flex; flex-wrap: wrap; gap: 10px 26px; align-items: center; background: var(--tint-blue);
  border: 1px solid var(--border); border-radius: 12px; padding: 12px 18px; margin-bottom: 14px; }
.exp-item { display: flex; flex-direction: column; gap: 2px; }
.exp-k { font-size: 11px; color: var(--text-3); }
.exp-money { font-size: 16px; font-weight: 700; color: var(--c-blue); font-variant-numeric: tabular-nums; }
.exp-sub { font-size: 11px; color: var(--text-3); margin-left: 6px; }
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
.asof { font-size: 12px; color: var(--text-3); }
.mini.ai-pop { color: var(--c-blue); }
.mini.ai-pop:hover { background: var(--tint-blue); }
.ai-pop-mask { position: fixed; inset: 0; background: rgba(0,0,0,.5); z-index: 100;
  display: flex; align-items: center; justify-content: center; }
.ai-pop-card { width: min(560px, 90vw); max-height: 70vh; overflow: auto;
  background: var(--bg-card); border-radius: 14px; padding: 22px 24px; box-shadow: 0 12px 40px rgba(0,0,0,.3); }
.ai-pop-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }
.ai-pop-close { background: var(--bg-subtle); border: 0; border-radius: 50%; width: 28px; height: 28px;
  font-size: 16px; cursor: pointer; color: var(--text-2); }
.ai-pop-close:hover { color: var(--c-red); }
.ai-pop-body { font-size: 13px; line-height: 1.9; white-space: pre-wrap; color: var(--text-1); }
.ai-pop-src { font-size: 11px; color: var(--text-3); margin-top: 10px; }
</style>

<style scoped>
.sk-wrap { margin-bottom: 12px; }
.mini.ai-pop { color: var(--c-blue); }
.mini.ai-pop:hover { background: var(--tint-blue); }
.ai-pop-mask { position: fixed; inset: 0; background: rgba(0,0,0,.5); z-index: 100;
  display: flex; align-items: center; justify-content: center; }
.ai-pop-card { width: min(560px, 90vw); max-height: 70vh; overflow: auto;
  background: var(--bg-card); border-radius: 14px; padding: 22px 24px; box-shadow: 0 12px 40px rgba(0,0,0,.3); }
.ai-pop-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }
.ai-pop-close { background: var(--bg-subtle); border: 0; border-radius: 50%; width: 28px; height: 28px;
  font-size: 16px; cursor: pointer; color: var(--text-2); }
.ai-pop-close:hover { color: var(--c-red); }
.ai-pop-body { font-size: 13px; line-height: 1.9; white-space: pre-wrap; color: var(--text-1); }
.ai-pop-src { font-size: 11px; color: var(--text-3); margin-top: 10px; }
</style>

<style scoped>
.diag-card { background: var(--bg-card); border-radius: 12px; padding: 20px; box-shadow: var(--shadow-card); margin: 14px 0; }
.diag-t { font-weight: 700; margin-bottom: 8px; }
.diag-src { font-size: 12px; color: var(--text-3); font-weight: 400; margin-left: 8px; }
.diag-body { font-size: 13px; line-height: 1.8; white-space: pre-wrap; }
.mini.ai-pop { color: var(--c-blue); }
.mini.ai-pop:hover { background: var(--tint-blue); }
.ai-pop-mask { position: fixed; inset: 0; background: rgba(0,0,0,.5); z-index: 100;
  display: flex; align-items: center; justify-content: center; }
.ai-pop-card { width: min(560px, 90vw); max-height: 70vh; overflow: auto;
  background: var(--bg-card); border-radius: 14px; padding: 22px 24px; box-shadow: 0 12px 40px rgba(0,0,0,.3); }
.ai-pop-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }
.ai-pop-close { background: var(--bg-subtle); border: 0; border-radius: 50%; width: 28px; height: 28px;
  font-size: 16px; cursor: pointer; color: var(--text-2); }
.ai-pop-close:hover { color: var(--c-red); }
.ai-pop-body { font-size: 13px; line-height: 1.9; white-space: pre-wrap; color: var(--text-1); }
.ai-pop-src { font-size: 11px; color: var(--text-3); margin-top: 10px; }
</style>
