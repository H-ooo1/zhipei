<template>
  <div class="market-page">
    <!-- 页签 -->
    <div class="tabs">
      <button v-for="t in ['大盘', '板块', '个股']" :key="t" :class="{ active: tab === t }" @click="tab = t">
        {{ t }}
      </button>
    </div>

    <p v-if="!data" class="empty">行情加载中…（首次拉取全市场快照约需十几秒）</p>

    <!-- 大盘 -->
    <div v-else-if="tab === '大盘'" class="card">
      <div class="status-row">
        <div>
          <p class="status" :class="data?.status.label">{{ data?.status.label }}</p>
          <p class="date">{{ data?.status.date }}</p>
        </div>
        <div v-if="data?.fund_flow" class="fund">
          <p class="v" :class="data?.fund_flow.today >= 0 ? 'up' : 'down'">
            {{ data?.fund_flow.today >= 0 ? '+' : '' }}{{ fmtYi(data?.fund_flow.today) }}
          </p>
          <p class="k">大盘主力资金净流入</p>
        </div>
      </div>

      <div class="idx-cards">
        <div v-for="idx in data?.indices.indices" :key="idx.name" class="idx-card"
             :class="idx.change_pct >= 0 ? 'red-bg' : 'green-bg'">
          <p class="name">{{ idx.name }}</p>
          <p class="price" :class="idx.change_pct >= 0 ? 'up' : 'down'">{{ idx.price }}</p>
          <p class="chg" :class="idx.change_pct >= 0 ? 'up' : 'down'">
            {{ idx.change_pct >= 0 ? '+' : '' }}{{ idx.change_pct }}%
          </p>
        </div>
      </div>

      <template v-if="data?.advance_decline">
        <div class="ad-row">
          <span class="down">跌{{ data?.advance_decline.down }}</span>
          <span class="flat">{{ data?.advance_decline.flat }} 平</span>
          <span class="up">涨{{ data?.advance_decline.up }}</span>
        </div>
        <div class="ad-bar">
          <div class="seg green" :style="{ width: adWidth.down + '%' }"></div>
          <div class="seg gray" :style="{ width: adWidth.flat + '%' }"></div>
          <div class="seg red" :style="{ width: adWidth.up + '%' }"></div>
        </div>
        <p class="amount">
          今日成交额总计 <b>{{ fmtYi(data?.advance_decline.total_amount) }}</b>
          <span v-if="data?.fund_flow?.today != null && data?.fund_flow?.yesterday != null" class="k">
            （上一交易日主力净流入 {{ fmtYi(data?.fund_flow.yesterday) }}）
          </span>
        </p>
      </template>
    </div>

    <!-- 板块 -->
    <div v-else-if="tab === '板块'" class="card">
      <div class="b-head">
        <h2>{{ boardType === 'industry' ? '行业板块' : '概念板块' }}涨跌幅</h2>
        <div class="sub-tabs">
          <button :class="{ active: boardType === 'industry' }" @click="boardType = 'industry'">行业</button>
          <button :class="{ active: boardType === 'concept' }" :disabled="!(data.concepts?.available)"
                  :title="data.concepts?.available ? '' : '概念数据源暂不可用（东财风控中）'"
                  @click="data.concepts?.available && (boardType = 'concept')">概念</button>
        </div>
      </div>

      <!-- 涨幅大卡（图一风格） -->
      <p v-if="conceptUnavailable" class="empty">
        概念板块数据源暂不可用（东财风控中）——请切换「行业」查看实时板块行情
      </p>
      <template v-else>
        <p class="sec-title up-t">▲ 领涨板块</p>
        <p v-if="!upBoards.length" class="empty">今日暂无上涨板块</p>
        <div v-else class="big-grid">
          <div v-for="b in upBoards" :key="b.name" class="big-card">
            <p class="bname">{{ b.name }}</p>
            <p class="big-pct">
              <span class="tri" :class="b.change_pct >= 0 ? 'up' : 'down'">{{ b.change_pct >= 0 ? '▲' : '▼' }}</span>
              <span :class="b.change_pct >= 0 ? 'up' : 'down'">
                {{ b.change_pct >= 0 ? '+' : '' }}{{ b.change_pct.toFixed(2) }}%
              </span>
            </p>
          </div>
        </div>

        <p class="sec-title down-t">▼ 领跌板块</p>
        <p v-if="!downBoards.length" class="empty">今日暂无下跌板块</p>
        <div v-else class="big-grid">
          <div v-for="b in downBoards" :key="b.name" class="big-card">
            <p class="bname">{{ b.name }}</p>
            <p class="big-pct">
              <span class="tri" :class="b.change_pct >= 0 ? 'up' : 'down'">{{ b.change_pct >= 0 ? '▲' : '▼' }}</span>
              <span :class="b.change_pct >= 0 ? 'up' : 'down'">
                {{ b.change_pct >= 0 ? '+' : '' }}{{ b.change_pct.toFixed(2) }}%
              </span>
            </p>
          </div>
        </div>
      </template>

      <!-- 主力资金流 TOP20（图二风格） -->
      <p class="sec-title">全天主力资金流向
        <span class="src" v-if="data?.monitor?.sector_flow?.snapshot">⚠️ 最近快照（数据截至 {{ data?.monitor?.sector_flow?.as_of }}，实时源临时限流）</span>
        <span class="src" v-else>数据来自东方财富，仅作数据分析，不构成理财推荐</span>
      </p>
      <div class="flow-duo">
        <div class="flow-col">
          <p class="flow-t up">主力净流入 TOP20</p>
          <div v-for="(s, i) in topInflow" :key="'i' + s.name" class="flow-row">
            <span class="rank" :class="{ hot: i < 3 }">{{ i + 1 }}</span>
            <span class="fname">{{ s.name }}</span>
            <div class="fbar"><div class="fbar-in" :style="{ width: barW(s.main_net, topInflow) + '%' }"></div></div>
            <span class="fval up">{{ s.main_net >= 0 ? '+' : '' }}{{ fmtYi(s.main_net) }}</span>
          </div>
        </div>
        <div class="flow-col">
          <p class="flow-t down">主力净流出 TOP20</p>
          <div v-for="(s, i) in topOutflow" :key="'o' + s.name" class="flow-row">
            <span class="rank" :class="{ hot: i < 3 }">{{ i + 1 }}</span>
            <span class="fname">{{ s.name }}</span>
            <div class="fbar"><div class="fbar-out" :style="{ width: barW(s.main_net, topOutflow) + '%' }"></div></div>
            <span class="fval down">{{ fmtYi(s.main_net) }}</span>
          </div>
        </div>
      </div>
    </div>

    <!-- 个股 -->
    <div v-else-if="tab === '个股'" class="card">
      <template v-if="data?.stock_rank?.gainers?.length">
        <h2>个股涨跌幅榜（全 A 股实时）</h2>
        <p class="tip">来自全市场实时快照，与交易页可搜索的标的同源。点击任意行查看 K 线详情。</p>
        <div class="rank-duo">
        <div>
          <p class="rank-t up">涨幅榜 TOP15</p>
          <table>
            <tr v-for="s in (data?.stock_rank?.gainers || [])" :key="s.code" class="stock-row" @click="viewStock(s.pid)">
              <td><b>{{ s.code }}</b> {{ s.name }}</td>
              <td>{{ s.price }}</td>
              <td class="up">{{ s.change_pct == null ? '—' : '+' + s.change_pct + '%' }}</td>
            </tr>
          </table>
        </div>
        <div>
          <p class="rank-t down">跌幅榜 TOP15</p>
          <table>
            <tr v-for="s in (data?.stock_rank?.losers || [])" :key="s.code" class="stock-row" @click="viewStock(s.pid)">
              <td><b>{{ s.code }}</b> {{ s.name }}</td>
              <td>{{ s.price }}</td>
              <td class="down">{{ s.change_pct == null ? '—' : s.change_pct + '%' }}</td>
            </tr>
          </table>
        </div>
        </div>
      </template>

      <!-- 东财榜不可用时的热门股实时榜（腾讯源） -->
      <template v-else>
        <h2>热门股实时 <span class="src">腾讯源 · 50 只成交活跃股 · 点击行查看详情</span></h2>
        <p class="tip">{{ hot.as_of ? '数据截至 ' + hot.as_of : '热门股实时行情（腾讯源）' }} · 点击行查看风险画像详情。</p>
        <p v-if="!hot.available" class="empty">{{ hot.message || '加载中…' }}</p>
        <table v-else class="hot-t">
          <thead>
            <tr><th>标的</th><th>现价</th><th>涨跌幅</th><th>最高</th><th>最低</th><th>换手率</th><th>量比</th><th>成交额</th></tr>
          </thead>
          <tbody>
            <tr v-for="s in hot.rows" :key="s.code" class="stock-row" @click="viewStockByCode(s.code)">
              <td><b>{{ s.code }}</b> {{ s.name }}</td>
              <td>{{ s.price }}</td>
              <td :class="(s.change_pct ?? 0) >= 0 ? 'up' : 'down'">
                {{ s.change_pct == null ? '—' : (s.change_pct >= 0 ? '+' : '') + s.change_pct + '%' }}
              </td>
              <td>{{ s.high ?? '—' }}</td>
              <td>{{ s.low ?? '—' }}</td>
              <td>{{ s.turnover_rate == null ? '—' : s.turnover_rate + '%' }}</td>
              <td class="hl">{{ s.volume_ratio ?? '—' }}</td>
              <td>{{ fmtYi(s.amount) }}</td>
            </tr>
          </tbody>
        </table>
      </template>
    </div>

    
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import api from '../api'
import { useRouter } from 'vue-router'

const router = useRouter()

function viewStock(pid) {
  if (pid) router.push({ path: '/quant', query: { pid } })
}

const tab = ref('大盘')
const boardType = ref('industry')
const data = ref(null)
let timer = null

const adWidth = computed(() => {
  const ad = data.value?.advance_decline
  if (!ad) return { up: 0, down: 0, flat: 0 }
  const total = ad.up + ad.down + ad.flat || 1
  return {
    up: (ad.up / total) * 100,
    down: (ad.down / total) * 100,
    flat: (ad.flat / total) * 100,
  }
})

function fmtYi(v) {
  if (v == null) return '—'
  // 入参单位统一为「元」：≥1亿 → X.XX亿；≥1万 → X.X万；不足1万 → 原值
  const a = Math.abs(v)
  const sign = v < 0 ? '-' : ''
  if (a >= 1e8) {
    const yi = a / 1e8
    return sign + (yi >= 100 ? yi.toFixed(0) : yi.toFixed(2)) + '亿'
  }
  if (a >= 1e4) return sign + (a / 1e4).toFixed(1) + '万'
  return sign + a.toFixed(0)
}

async function load() {
  try {
    const { data: d } = await api.get('/quant/market-tabs')
    data.value = d
  } catch { /* 静默，下轮刷新 */ }
  if (!data.value?.stock_rank?.gainers?.length) loadHot()
}

const topInflow = computed(() => data.value?.monitor?.sector_flow?.top_inflow || [])
const topOutflow = computed(() => data.value?.monitor?.sector_flow?.top_outflow || [])
const hot = ref({ available: false, rows: [], message: '加载中…' })

async function loadHot() {
  try {
    const { data: h } = await api.get('/quant/hot-stocks')
    hot.value = h
  } catch { /* 静默，下轮刷新 */ }
}

function viewStockByCode(code) {
  router.push({ path: '/quant', query: { code } })
}

function barW(v, rows) {
  const vals = (rows || []).map((r) => Math.abs(r.main_net || 0))
  const max = Math.max(...vals, 1e-9)
  return Math.max(4, Math.abs(v || 0) / max * 100)
}

const curBoards = computed(() => {
  if (boardType.value === 'concept') {
    const c = data.value?.concepts
    return c?.available ? (c.all || []) : []
  }
  return data.value?.boards?.all || []
})
const conceptUnavailable = computed(() => boardType.value === 'concept' && !(data.value?.concepts?.available))
const upBoards = computed(() => curBoards.value.filter((b) => b.change_pct != null && b.change_pct >= 0).slice(0, 24))
const downBoards = computed(() => curBoards.value.filter((b) => b.change_pct != null && b.change_pct < 0).sort((a, b) => a.change_pct - b.change_pct).slice(0, 24))

const monitor = ref(null)


watch(tab, (v) => {
})

function miniLine(points) {
  if (!points?.length) return ''
  const closes = points.map((p) => p.close)
  const min = Math.min(...closes)
  const max = Math.max(...closes)
  const range = max - min || 1
  return closes.map((v, i) =>
    `${((i / (closes.length - 1)) * 292 + 4).toFixed(1)},${(85 - ((v - min) / range) * 75).toFixed(1)}`
  ).join(' ')
}

onMounted(() => {
  load()
  timer = setInterval(() => {
    const now = new Date()
    const day = now.getDay()
    const hm = now.getHours() * 60 + now.getMinutes()
    const am = hm >= 9 * 60 + 30 && hm <= 11 * 60 + 30
    const pm = hm >= 13 * 60 && hm <= 15 * 60
    const open = day >= 1 && day <= 5 && (am || pm)
    if (!open || document.hidden) return  // 收盘/周末/后台：保持快照
    load()
  }, 60000)
})

onBeforeUnmount(() => clearInterval(timer))
</script>

<style scoped>
.market-page { display: grid; gap: 16px; }
.monitor { display: grid; gap: 14px; }
.m-head { display: flex; justify-content: space-between; align-items: baseline; }
.m-head h2 { font-size: 16px; }
.m-date { font-size: 12px; color: var(--text-2); }
.m-title { font-size: 13px; color: var(--text-2); margin-top: 6px; }
.grid3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; }
.grid2 { display: grid; grid-template-columns: repeat(2, 1fr); gap: 10px; }
.m-panel { background: #171c26; border: 1px solid #2a3140; border-radius: 10px; padding: 10px 12px; }
.m-panel-head { display: flex; justify-content: space-between; margin-bottom: 6px; }
.m-panel-head b { color: #e8eaf0; font-size: 13px; }
.m-panel-head span { font-size: 14px; font-weight: 700; }
.m-table table { width: 100%; border-collapse: collapse; font-size: 13px; background: #171c26; color: #d5dae6; }
.m-table th { text-align: left; padding: 8px 10px; color: #8a94a8; border-bottom: 1px solid #2a3140; }
.m-table td { padding: 6px 10px; border-bottom: 1px solid #222936; }
.m-table tr.stock-row { cursor: pointer; }
.m-table tr.stock-row:hover { background: #20263348; }
.m-table .hl { color: var(--c-gold); font-weight: 700; }
.m-note { font-size: 11px; color: var(--text-3); }
.tabs { display: flex; gap: 8px; }
.tabs button { flex: 1; border: 0; background: var(--bg-card); color: var(--text-2); padding: 12px 0; border-radius: 12px; cursor: pointer; font-size: 16px; font-weight: 600; box-shadow: var(--shadow-card); }
.tabs button.active { background: var(--btn-blue); color: #fff; }
.card { background: var(--bg-card); border-radius: 12px; padding: 22px; box-shadow: var(--shadow-card); }
.b-head { display: flex; justify-content: space-between; align-items: center; }
.sub-tabs { display: flex; gap: 6px; }
.sub-tabs button { border: 1px solid var(--border-strong); background: var(--bg-card); color: var(--text-2); padding: 4px 16px; border-radius: 14px; cursor: pointer; font-size: 12px; }
.sub-tabs button.active { background: var(--c-blue); border-color: var(--c-blue); color: #fff; }
.status-row { display: flex; justify-content: space-between; align-items: center; }
.status { font-size: 22px; font-weight: 700; }
.date { color: var(--text-2); font-size: 13px; margin-top: 2px; }
.fund { text-align: right; }
.fund .v { font-size: 22px; font-weight: 700; }
.fund .k { font-size: 12px; color: var(--text-2); }
.idx-cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px; margin-top: 18px; }
.idx-card { border-radius: 12px; padding: 16px; text-align: center; }
.idx-card.red-bg { background: var(--tint-red); border: 1px solid var(--tint-red); }
.idx-card.green-bg { background: var(--tint-green); border: 1px solid var(--tint-green); }
.idx-card .name { font-size: 14px; color: var(--text-2); }
.idx-card .price { font-size: 24px; font-weight: 700; margin: 4px 0; }
.idx-card .chg { font-size: 13px; font-weight: 600; }
.up { color: var(--c-red); }
.down { color: var(--c-green); }
.flat { color: var(--text-3); }
.ad-row { display: flex; justify-content: space-between; margin-top: 20px; font-size: 16px; font-weight: 600; }
.ad-bar { display: flex; height: 8px; border-radius: 4px; overflow: hidden; margin-top: 8px; }
.seg.green { background: var(--c-green); }
.seg.red { background: var(--c-red); }
.seg.gray { background: var(--border-strong); }
.amount { margin-top: 12px; font-size: 14px; color: var(--text-1); }
.amount .k { color: var(--text-3); font-size: 12px; }
.tip { color: var(--text-2); font-size: 13px; margin: 6px 0 12px; }
.empty { color: var(--text-3); font-size: 14px; padding: 8px 0; }
.sec-title { font-size: 15px; font-weight: 700; margin: 18px 0 10px; }
.sec-title .src { font-size: 11px; color: var(--text-3); font-weight: 400; margin-left: 8px; }
.up-t { color: var(--c-red); }
.down-t { color: var(--c-green); }
.big-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 10px; }
.big-card { background: var(--bg-subtle); border: 1px solid var(--border); border-radius: 12px; padding: 14px 18px; }
.big-card .bname { font-size: 14px; color: var(--text-2); margin-bottom: 4px; }
.big-pct { font-size: 24px; font-weight: 800; display: flex; align-items: center; gap: 8px; font-variant-numeric: tabular-nums; }
.tri { font-size: 14px; }
.tri.up { color: var(--c-red); }
.tri.down { color: var(--c-green); }
.flow-duo { display: grid; grid-template-columns: 1fr 1fr; gap: 24px; }
@media (max-width: 800px) { .flow-duo { grid-template-columns: 1fr; } }
.flow-t { font-size: 15px; font-weight: 700; margin-bottom: 10px; }
.flow-row { display: grid; grid-template-columns: 26px 96px 1fr 76px; gap: 8px; align-items: center; padding: 5px 0; border-bottom: 1px dashed var(--bg-subtle); }
.rank { width: 20px; height: 20px; border-radius: 5px; background: var(--border); color: var(--text-2); font-size: 11px; display: flex; align-items: center; justify-content: center; font-weight: 700; }
.rank.hot { background: var(--c-red); color: #fff; }
.fname { font-size: 13px; color: var(--text-1); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.fbar { height: 8px; border-radius: 4px; background: var(--bg-subtle); overflow: hidden; }
.fbar-in { height: 100%; background: linear-gradient(90deg, #f5b5b1, var(--c-red)); border-radius: 4px; }
.fbar-out { height: 100%; background: linear-gradient(90deg, #a8d8b9, var(--c-green)); border-radius: 4px; }
.fval { font-size: 12px; font-weight: 700; text-align: right; font-variant-numeric: tabular-nums; }
.board-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); gap: 10px; }
.board { display: flex; justify-content: space-between; align-items: center; gap: 8px; border-radius: 10px; padding: 10px 14px; min-width: 0; background: var(--bg-subtle); border: 1px solid var(--border); }
.board .bname { color: var(--text-1); font-size: 14px; font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.board .bpct { font-size: 13px; font-weight: 700; flex: none; padding: 3px 10px; border-radius: 14px; font-variant-numeric: tabular-nums; }
.board .bpct.up { background: var(--tint-red); color: var(--c-red); }
.board .bpct.down { background: var(--tint-green); color: var(--c-green); }
.board.red-bg, .board.green-bg { background: var(--bg-subtle); border: 1px solid var(--border); }
.rank-duo { display: grid; grid-template-columns: 1fr 1fr; gap: 20px; }
@media (max-width: 800px) { .rank-duo { grid-template-columns: 1fr; } }
.rank-t { font-weight: 700; font-size: 14px; margin-bottom: 8px; }
.rank-duo table { width: 100%; border-collapse: collapse; font-size: 13px; }
.hot-t { width: 100%; border-collapse: collapse; font-size: 13px; }
.hot-t th { text-align: left; padding: 8px 10px; color: var(--text-3); border-bottom: 1px solid var(--border); }
.hot-t td { padding: 6px 10px; border-bottom: 1px dashed var(--border); }
.hot-t .hl { color: var(--c-gold); font-weight: 700; }
.rank-duo td { padding: 4px 6px; border-bottom: 1px dashed var(--border); }
.stock-row { cursor: pointer; }
.stock-row:hover { background: var(--tint-blue); }
.rank-duo td:first-child { max-width: 220px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
</style>
