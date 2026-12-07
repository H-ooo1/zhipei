<template>
  <div class="quant-page">
    <div class="card">
      <h2>风险画像 · 按需加载</h2>
      <p class="tip">
        全 A 股 5590 只的画像不预计算——<b>搜索到的</b>或<b>加入自选的</b>标的才拉取真实历史行情计算指标。
        指标口径：年化收益 / 年化波动 / 最大回撤 / 夏普比率（近一年日线，前复权）。
      </p>

      <div class="search-row">
        <input v-model.trim="searchQ" maxlength="12"
               placeholder="🔍 输入代码或名称，如 600519 / 茅台 / 宁德时代" @keyup.enter="doSearch" />
        <button class="btn" :disabled="searchBusy" @click="doSearch">{{ searchBusy ? '搜索中…' : '搜索' }}</button>
      </div>
      <p v-if="searchError" class="error">{{ searchError }}</p>

      <div v-if="results.length" class="results">
        <p class="label">搜索结果（点击「查画像」按需计算）</p>
        <div v-for="p in results" :key="p.id" class="result-row" :title="'点击查看 ' + p.name + ' 详情'"
             @click="openDetail(p)">
          <span class="name">
            <b>{{ p.code }}</b> {{ p.name }}
            <span class="badge" :class="'r' + p.risk_level">{{ p.risk_label }}</span>
            <span v-if="p.curated" class="curated">精选</span>
          </span>
          <span class="ops">
            <span class="price">¥{{ p.latest_price }}</span>
            <button class="mini" @click="loadTempProfile(p.id)">查画像</button>
            <button class="mini kline" @click="openDetail(p)">K线</button>
            <button class="mini star" :class="{ on: inWatchlist(p.id) }" @click="toggleWatchById(p.id)">
              {{ inWatchlist(p.id) ? '★ 已自选' : '☆ 加自选' }}
            </button>
          </span>
        </div>
      </div>
    </div>

    <!-- K线详情面板 -->
    <div v-if="detail" ref="detailAnchor" class="card detail-card">
      <div class="d-head">
        <div>
          <span class="asof-tag" style="font-size:12px; color: var(--text-3); margin-left: 10px">📅 数据截至 {{ detail.as_of || '—' }}</span>
          <button class="mini ai-pop" @click="openAiPop(detail)">🤖 AI 分析</button>
          <h2 style="display: inline">{{ detail.code }} {{ detail.name }} · K线与实时行情
            <button class="mini star" :class="{ on: inWatchlist(detail.id) }"
                    style="margin-left: 10px; vertical-align: middle"
                    @click="toggleWatchById(detail.id); detail && (detail._force = Date.now())">
              {{ inWatchlist(detail.id) ? '★ 已自选' : '☆ 加自选' }}
            </button>
          </h2>
          <p v-if="detail.rt && detail.rt.available" class="rt-strip">
            <b :class="detail.rt.change_pct >= 0 ? 'up' : 'down'">¥{{ detail.rt.price }}
              ({{ detail.rt.change_pct >= 0 ? '+' : '' }}{{ detail.rt.change_pct }}%)</b>
            <span>今开 ¥{{ detail.rt.open ?? '—' }}</span>
            <span>最高 ¥{{ detail.rt.high ?? '—' }}</span>
            <span>最低 ¥{{ detail.rt.low ?? '—' }}</span>
            <span>量比 <b class="hl">{{ detail.rt.volume_ratio ?? '—' }}</b></span>
            <span>换手率 <b class="hl">{{ detail.rt.turnover_rate ?? '—' }}%</b></span>
            <span>成交额 ¥{{ fmtYi(detail.rt.amount) }}</span>
            <span class="live">● 每30秒自动刷新</span>
          </p>
          <p v-else class="rt-strip off">实时快照暂不可用（非交易时段或行情源异常），以下K线仍可查看</p>
        </div>
        <div class="d-ops">
          <button class="mini" :class="{ on: detail.period === 'daily' }" @click="setPeriod('daily')">日K</button>
          <button class="mini" :class="{ on: detail.period === 'weekly' }" @click="setPeriod('weekly')">周K</button>
          <button class="mini" :class="{ on: detail.period === 'monthly' }" @click="setPeriod('monthly')">月K</button>
          <span class="adj-div"></span>
          <button class="mini" :class="{ on: adjust === 'qfq' }" @click="setAdjust('qfq')">前复权</button>
          <button class="mini" :class="{ on: adjust === 'none' }" @click="setAdjust('none')">不复权</button>
          <button class="mini" :class="{ on: detail.period === 'minute' }" @click="setPeriod('minute')">分时</button>
          <label class="ind-toggle"><input type="checkbox" v-model="showMA" /> MA</label>
          <label class="ind-toggle"><input type="checkbox" v-model="showBOLL" /> BOLL</label>
          <label class="ind-toggle"><input type="checkbox" v-model="showMACD" /> MACD</label>
          <button class="mini" @click="detail = null">收起</button>
        </div>
      </div>

      <p v-if="detail.loading" class="empty">K线数据加载中…</p>
      <p v-else-if="detail.error" class="error">{{ detail.error }}</p>
      <template v-else>
        <p class="kline-src">数据源：{{ detail.data_source.startsWith('akshare') ? '真实行情（腾讯/东方财富）' : '模拟K线（源不可用已降级）' }}</p>
        <div class="kline-dark">
        <!-- 行情条：官方式大字现价 + 高低开/量比/换手/额 -->
        <div class="kq-bar">
          <div class="kq-price">
            <p class="big" :class="priceUp ? 'up' : 'down'">{{ detail.rt?.price ?? detail.latest_price }}</p>
            <p class="chg" :class="priceUp ? 'up' : 'down'">
              {{ (detail.rt?.change_pct ?? 0) >= 0 ? '+' : '' }}{{ detail.rt?.change_pct ?? 0 }}%
            </p>
          </div>
          <div class="kq-grid">
            <div><span>高</span><b class="up">{{ detail.rt?.high ?? '—' }}</b></div>
            <div><span>低</span><b class="down">{{ detail.rt?.low ?? '—' }}</b></div>
            <div><span>开</span><b>{{ detail.rt?.open ?? '—' }}</b></div>
            <div><span>量比</span><b class="gold">{{ detail.rt?.volume_ratio ?? '—' }}</b></div>
            <div><span>换手</span><b>{{ detail.rt?.turnover_rate == null ? '—' : detail.rt.turnover_rate + '%' }}</b></div>
            <div><span>总额</span><b>{{ fmtYi(detail.rt?.amount) }}</b></div>
          </div>
        </div>
        <!-- 均线图例条（随十字线更新，官方样式） -->
        <div class="ma-legend" v-if="detail.period !== 'minute'">
          <span class="ml">MA5 <b style="color:#e8eaf0">{{ maAtSel[5]?.v ?? '—' }}</b></span>
          <span class="ml">MA10 <b style="color:var(--c-gold)">{{ maAtSel[10]?.v ?? '—' }}</b></span>
          <span class="ml">MA20 <b style="color:#b03bd4">{{ maAtSel[20]?.v ?? '—' }}</b></span>
          <span class="ml">MA60 <b style="color:#26a69a">{{ maAtSel[60]?.v ?? '—' }}</b></span>
        </div>
        <!-- 选中时刻信息条（悬停/点击更新） -->
        <div v-if="selBar" class="sel-bar dk">
          <b>{{ selBar.date }}</b>
          <span>开 ¥{{ selBar.open }}</span>
          <span>高 ¥{{ selBar.high }}</span>
          <span>低 ¥{{ selBar.low }}</span>
          <span :class="selBar.close >= selBar.open ? 'up' : 'down'">收 ¥{{ selBar.close }}（{{ selChg }}）</span>
          <span>成交量 {{ fmtVol(selBar.volume) }}</span>
          <template v-if="showMA && detail.period !== 'minute'">
            <span v-for="(line, n) in maAtSel" :key="n" :style="{ color: line.color }">MA{{ n }}: {{ line.v }}</span>
          </template>
          <span class="rsi" :class="rsiState.cls">RSI(14): {{ rsiValue ?? '—' }}{{ rsiState.text }}</span>
          <span class="k">← 移动鼠标或点击查看任一时刻</span>
        </div>
        <!-- 图表区（横向滚动，可回看历史日期） -->
        <div class="chart-scroll" ref="scrollRef" @wheel.prevent="onWheel">
        <!-- 分时：价格折线 + 面积 -->
        <svg v-if="detail.period === 'minute'" :viewBox="`0 0 ${chartW} 240`"
             width="100%" height="240" preserveAspectRatio="none"
             @mousedown="onChartDown" @mousemove="onChartDrag" @mouseup="onChartUp" @mouseleave="onLeave" @click="onChartEvt">
          <g v-for="g in priceGrid" :key="'g' + g.p">
            <line :x1="50" :x2="chartW - 46" :y1="g.y" :y2="g.y" stroke="#21262d" stroke-width="1" />
            <text :x="chartW - 44" :y="g.y + 4" class="plabel dk">{{ g.label }}</text>
          </g>
          <polygon :points="lineArea" fill="rgba(46,224,200,.10)" />
          <polyline :points="linePath" fill="none" stroke="#2ee0c8" stroke-width="2" />
          <polyline v-if="avgPath" :points="avgPath" fill="none" stroke="#e3b341" stroke-width="1.5" />
          <line v-if="selIdx >= 0" :x1="selX" :x2="selX" y1="10" y2="210" stroke="#e3b341" stroke-dasharray="3 3" />
          <!-- 最新价虚线 -->
          <g v-for="(m, mi) in tradeMarkers" :key="'tm' + mi">
            <polygon :points="markerPoints(m)"
                     :fill="m.direction === 'buy' ? '#e0343c' : '#00a854'"
                     stroke="#fff" stroke-width="0.8" />
          </g>
          <g v-if="lastPriceY != null && detail.period !== 'minute'">
            <line :x1="50" :x2="chartW - 46" :y1="lastPriceY" :y2="lastPriceY"
                  stroke="#e3b341" stroke-width="1" stroke-dasharray="5 4" opacity="0.7" />
            <rect :x="chartW - 46" :y="lastPriceY - 9" width="52" height="16" fill="#e3b341" rx="2" />
            <text :x="chartW - 45" :y="lastPriceY + 3" font-size="10" fill="#0d1117">{{ lastPriceLabel }}</text>
          </g>
          <g v-if="mouseY != null">
            <line x1="50" :x2="chartW - 46" :y1="mouseY" :y2="mouseY" stroke="#e3b341" stroke-dasharray="3 3" />
            <rect :x="chartW - 46" :y="mouseY - 9" width="44" height="16" fill="#e3b341" rx="2" />
            <text :x="chartW - 24" :y="mouseY + 3" text-anchor="middle" class="axis-tag">{{ mouseYPrice?.toFixed(2) }}</text>
          </g>
          <g v-for="(c, i) in viewBars" :key="i">
            <text v-if="i % timeTick === 0" :x="xOf(i)" y="236" text-anchor="middle"
                  class="tlabel dk">{{ tickLabel(c.date) }}</text>
          </g>
        </svg>
        <!-- 日K：蜡烛图 -->
        <svg v-else :viewBox="`0 0 ${chartW} 240`" width="100%" height="240" preserveAspectRatio="none"
             @mousedown="onChartDown" @mousemove="onChartDrag" @mouseup="onChartUp" @mouseleave="onLeave" @click="onChartEvt">
          <g v-for="g in priceGrid" :key="'g' + g.p">
            <line :x1="50" :x2="chartW - 46" :y1="g.y" :y2="g.y" stroke="#21262d" stroke-width="1" />
            <text :x="chartW - 44" :y="g.y + 4" class="plabel dk">{{ g.label }}</text>
          </g>
          <g v-if="showBOLL">
            <polyline :points="bollPath('mid')" fill="none" stroke="#8a94a8" stroke-width="1" />
            <polyline :points="bollPath('up')" fill="none" stroke="#7aa2e8" stroke-width="1" stroke-dasharray="4 3" />
            <polyline :points="bollPath('low')" fill="none" stroke="#7aa2e8" stroke-width="1" stroke-dasharray="4 3" />
          </g>
          <g v-if="showMA">
            <polyline v-for="line in maPaths" :key="line.n" :points="line.path"
                      fill="none" :stroke="line.color" stroke-width="1.3" />
          </g>
          <g v-for="(c, i) in viewBars" :key="i">
            <line :x1="xOf(i)" :x2="xOf(i)"
                  :y1="chartY(c.high)" :y2="chartY(c.low)"
                  :stroke="c.close >= c.open ? 'var(--c-red)' : 'var(--c-green)'" stroke-width="1" />
            <rect :x="xOf(i) - candleW() / 2" :width="candleW()"
                  :y="chartY(Math.max(c.open, c.close))"
                  :height="Math.max(1, Math.abs(chartY(c.open) - chartY(c.close)))"
                  :fill="c.close >= c.open ? 'var(--c-red)' : 'var(--c-green)'" />
            <text v-if="i % timeTick === 0" :x="xOf(i)" y="236" text-anchor="middle"
                  class="tlabel dk">{{ tickLabel(c.date) }}</text>
          </g>
          <!-- 最新价虚线 -->
          <g v-for="(m, mi) in tradeMarkers" :key="'tm' + mi">
            <polygon :points="markerPoints(m)"
                     :fill="m.direction === 'buy' ? '#e0343c' : '#00a854'"
                     stroke="#fff" stroke-width="0.8" />
          </g>
          <g v-if="lastPriceY != null && detail.period !== 'minute'">
            <line :x1="50" :x2="chartW - 46" :y1="lastPriceY" :y2="lastPriceY"
                  stroke="#e3b341" stroke-width="1" stroke-dasharray="5 4" opacity="0.7" />
            <rect :x="chartW - 46" :y="lastPriceY - 9" width="52" height="16" fill="#e3b341" rx="2" />
            <text :x="chartW - 45" :y="lastPriceY + 3" font-size="10" fill="#0d1117">{{ lastPriceLabel }}</text>
          </g>
          <g v-if="mouseY != null">
            <line x1="50" :x2="chartW - 46" :y1="mouseY" :y2="mouseY" stroke="#e3b341" stroke-dasharray="3 3" />
            <rect :x="chartW - 46" :y="mouseY - 9" width="44" height="16" fill="#e3b341" rx="2" />
            <text :x="chartW - 24" :y="mouseY + 3" text-anchor="middle" class="axis-tag">{{ mouseYPrice?.toFixed(2) }}</text>
          </g>
          <line v-if="selIdx >= 0" :x1="selX" :x2="selX" y1="10" y2="210" stroke="#e3b341" stroke-dasharray="3 3" />
        </svg>
        <!-- 成交量柱 -->
        <p class="vol-title">成交量</p>
        <svg :viewBox="`0 0 ${chartW} 60`" width="100%" height="60" preserveAspectRatio="none">
          <rect v-for="(c, i) in viewBars" :key="i" :x="xOf(i) - candleW() / 2" :width="candleW()"
                :y="60 - volH(c.volume, detail.bars)" :height="volH(c.volume, detail.bars)"
                :fill="c.close >= c.open ? 'var(--c-red)' : 'var(--c-green)'" opacity="0.7" />
        </svg>
        <!-- MACD 副图 -->
        <div v-if="showMACD && detail.period !== 'minute'" class="macd-wrap">
          <p class="vol-title">MACD(12,26,9) <span class="macd-legend">DIF:{{ fmtN(macd.difLast) }} DEA:{{ fmtN(macd.deaLast) }}</span></p>
          <svg :viewBox="`0 0 ${chartW} 110`" width="100%" height="110" preserveAspectRatio="none">
            <line x1="50" :x2="chartW - 46" y1="55" y2="55" stroke="#3d444d" stroke-width="1" />
            <line x1="50" :x2="chartW - 46" y1="55" y2="55" stroke="#e3b341" stroke-width="0.6" stroke-dasharray="3 4" opacity="0.5" />
            <rect v-for="(v, j) in macd.hist.slice(viewStart)" :key="j" :x="xOf(j) - candleW() / 2" :width="candleW()"
                  :y="v >= 0 ? 55 - macd.hv(i) : 55" :height="macd.hv(i)"
                  :fill="v >= 0 ? '#f2545b' : '#2fbf71'" opacity="0.85" />
            <polyline :points="macdLine('dif')" fill="none" stroke="var(--c-gold)" stroke-width="1.3" />
            <polyline :points="macdLine('dea')" fill="none" stroke="var(--c-blue)" stroke-width="1.3" />
          </svg>
        </div>
        </div>
        </div>
        <p class="kline-note">红=收涨，绿=收跌；右轴为价格；图表可左右滑动回看更早日期（{{ periodLabel }}）。鼠标悬停/点击可定位任一时刻。</p>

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
        <!-- 五档盘口 + 资金流向 -->
        <div class="duo">
          <div class="depth">
            <p class="sub-t">五档盘口 <span class="live">● 实时</span></p>
            <template v-if="detail.depth?.available">
              <table class="depth-t">
                <tr v-for="d in [...detail.depth.asks].reverse()" :key="'s' + d.level" class="down">
                  <td>卖{{ d.level }}</td><td>{{ d.price ?? '—' }}</td><td>{{ fmtVol(d.volume) }}</td>
                </tr>
                <tr v-for="d in detail.depth.bids" :key="'b' + d.level" class="up">
                  <td>买{{ d.level }}</td><td>{{ d.price ?? '—' }}</td><td>{{ fmtVol(d.volume) }}</td>
                </tr>
              </table>
            </template>
            <p v-else class="empty">{{ detail.depth?.message || '盘口加载中…' }}</p>
          </div>
          <div class="flow">
            <p class="sub-t">资金流向 <span class="src">{{ detail.flow.date || '' }}</span></p>
            <template v-if="detail.flow?.available">
              <div class="frow" v-for="row in flowRows" :key="row.k">
                <span class="k">{{ row.k }}</span>
                <div class="bar-wrap">
                  <div class="bar" :class="row.v >= 0 ? 'in' : 'out'"
                       :style="{ width: Math.min(100, Math.abs(row.v) / flowMax * 100) + '%' }"></div>
                </div>
                <span class="c" :class="row.v >= 0 ? 'up' : 'down'">{{ fmtYi(row.v) }}</span>
              </div>
              <p class="src">主力 = 超大单 + 大单（机构与游资）；中单/小单近似散户资金。红=净流入，绿=净流出。</p>
            </template>
            <p v-else class="empty">{{ detail.flow?.message || '资金流向加载中…' }}</p>
          </div>
        </div>
      </template>
    </div>

    <div v-if="tempProfiles.length" ref="tempAnchor" class="card">
      <h2>刚查看的画像</h2>
      <div class="profiles">
        <ProfileCard v-for="q in tempProfiles" :key="'t' + q.product_id" :q="q"
                     :watching="inWatchlist(q.product_id)" :show-kline="true"
                     @toggle="toggleWatchById(q.product_id)" @kline="openDetailById(q.product_id)" />
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import api from '../api'
import { useRoute } from 'vue-router'
import ProfileCard from '../components/ProfileCard.vue'

const searchQ = ref('')
const results = ref([])
const searchError = ref('')
const searchBusy = ref(false)
const watchlist = ref([])
const profiles = ref([])
const wlLoading = ref(false)
const wlError = ref('')
const tempProfiles = ref([])
const detail = ref(null)
const tempAnchor = ref(null)
const detailAnchor = ref(null)
const mouseY = ref(null)

function scrollTo(anchor) {
  nextTick(() => anchor.value?.scrollIntoView({ behavior: 'smooth', block: 'start' }))
}

async function openDetailById(pid) {
  try {
    const { data } = await api.get(`/products/by-id/${pid}`)
    await openDetail(data)
  } catch { /* 忽略 */ }
}
const route = useRoute()

async function handleQueryPid() {
  const pid = Number(route.query.pid)
  const code = route.query.code
  try {
    if (pid) {
      const { data } = await api.get(`/products/by-id/${pid}`)
      await openDetail(data)
    } else if (code) {
      const { data } = await api.get('/products', { params: { search: code } })
      if (data.length) await openDetail(data[0])
    }
  } catch { /* 产品不存在则忽略 */ }
}
let refreshTimer = null
let pendingPeriod = localStorage.getItem('quant_period') || ''  // 打开详情时应用的周期偏好
const aiPop = ref(null)

async function openAiPop(p) {
  aiPop.value = { name: `${p.code} ${p.name}`, loading: true, text: '', source: '' }
  try {
    const { data } = await api.get(`/ai/kline-reading/${p.id}`)
    aiPop.value.text = data.reading || '暂无分析内容'
    aiPop.value.source = data.source || 'ai'
  } catch {
    aiPop.value.text = '分析生成失败，稍后再试。'
    aiPop.value.source = 'error'
  }
}

const timeTick = computed(() => Math.max(1, Math.ceil(viewBars.value.length / 10)))

const linePath = computed(() => {
  const arr = viewBars.value.map((b) => b.close)
  if (arr.length < 2) return ''
  return arr.map((v, j) => `${xOf(j).toFixed(1)},${chartY(v).toFixed(1)}`).join(' ')
})

const avgPath = computed(() => {
  const bars = viewBars.value
  if (detail.value?.period !== 'minute' || bars.length < 2) return ''
  let pv = 0
  let v = 0
  const pts = []
  bars.forEach((b, j) => {
    const vol = b.volume || 0
    pv += (b.close || 0) * vol
    v += vol
    if (v > 0) pts.push(`${xOf(j).toFixed(1)},${chartY(pv / v).toFixed(1)}`)
  })
  return pts.join(' ')
})

const lineArea = computed(() => {
  if (!linePath.value) return ''
  return linePath.value + ` ${(VIEW_W - 4).toFixed(1)},210 50,210`
})

const periodLabel = computed(() => ({
  daily: '日K，近3年，前复权', weekly: '周K，由日K聚合，近3年',
  monthly: '月K，由日K聚合，近3年', minute: '1分钟分时（当日）',
})[detail.value?.period] || '')

const scrollRef = ref(null)
const showMA = ref(true)
const showBOLL = ref(false)
const showMACD = ref(false)

// ---- 技术指标（纯前端计算） ----
function sma(values, n) {
  const out = []
  let sum = 0
  for (let i = 0; i < values.length; i++) {
    sum += values[i]
    if (i >= n) sum -= values[i - n]
    out.push(i >= n - 1 ? sum / n : null)
  }
  return out
}

function ema(values, n) {
  const k = 2 / (n + 1)
  const out = []
  let prev = null
  for (let i = 0; i < values.length; i++) {
    prev = i === 0 ? values[i] : values[i] * k + prev * (1 - k)
    out.push(prev)
  }
  return out
}

const closesArr = computed(() => (detail.value?.bars || []).map((b) => b.close))

const maSeries = computed(() => {
  const c = closesArr.value
  return { 5: sma(c, 5), 10: sma(c, 10), 20: sma(c, 20), 60: sma(c, 60) }
})

const MA_COLORS = { 5: 'var(--c-gold)', 10: 'var(--c-blue)', 20: '#b03bd4', 60: 'var(--c-green)' }

const maPaths = computed(() => {
  const bars = detail.value?.bars || []
  if (!bars.length || detail.value.period === 'minute') return []
  return Object.entries(maSeries.value).map(([n, arr]) => ({
    n,
    color: MA_COLORS[n],
    path: arr.map((v, i) => ({ v, i })).filter((d) => d.v != null)
      .map((d) => `${xOf(d.i)},${chartY(d.v).toFixed(1)}`).join(' '),
  }))
})

const maAtSel = computed(() => {
  const bars = detail.value?.bars || []
  const i = selIdx.value >= 0 ? selIdx.value : bars.length - 1
  if (i < 0) return {}
  const out = {}
  for (const [n, arr] of Object.entries(maSeries.value)) {
    if (arr[i] != null) out[n] = { v: arr[i].toFixed(2), color: MA_COLORS[n] }
  }
  return out
})

const bollSeries = computed(() => {
  const c = closesArr.value
  const mid = sma(c, 20)
  const up = [], low = []
  for (let i = 0; i < c.length; i++) {
    if (mid[i] == null) { up.push(null); low.push(null); continue }
    const slice = c.slice(i - 19, i + 1)
    const mean = mid[i]
    const sd = Math.sqrt(slice.reduce((s, x) => s + (x - mean) ** 2, 0) / 20)
    up.push(mean + 2 * sd)
    low.push(mean - 2 * sd)
  }
  return { mid, up, low }
})

const bollPath = computed(() => (key) => {
  const bars = detail.value?.bars || []
  return bollSeries.value[key].map((v, i) => ({ v, i })).filter((d) => d.v != null)
    .map((d) => `${xOf(d.i)},${chartY(d.v).toFixed(1)}`).join(' ')
})

const macd = computed(() => {
  const c = closesArr.value
  if (c.length < 26) return { hist: [], dif: [], dea: [], difLast: null, deaLast: null, hv: () => 0 }
  const e12 = ema(c, 12)
  const e26 = ema(c, 26)
  const dif = c.map((_, i) => e12[i] - e26[i])
  const dea = ema(dif, 9)
  const hist = dif.map((d, i) => (d - dea[i]) * 2)
  const maxAbs = Math.max(...hist.map((h) => Math.abs(h)), 1e-9)
  return {
    hist, dif, dea,
    difLast: dif.at(-1).toFixed(2), deaLast: dea.at(-1).toFixed(2),
    hv: (i) => Math.abs(hist[i]) / maxAbs * 48,
  }
})

const macdLine = computed(() => (key) => {
  const arr = macd.value[key]
  const vals = arr.filter((v) => v != null)
  const min = Math.min(...vals)
  const max = Math.max(...vals)
  const range = max - min || 1
  return arr.map((v, i) => ({ v, i })).filter((d) => d.v != null)
    .map((d) => `${xOf(d.i)},${(10 + (1 - (d.v - min) / range) * 90).toFixed(1)}`).join(' ')
})

const rsiValue = computed(() => {
  const c = closesArr.value
  if (c.length < 15) return null
  let gain = 0, loss = 0
  for (let i = c.length - 14; i < c.length; i++) {
    const d = c[i] - c[i - 1]
    if (d >= 0) gain += d
    else loss -= d
  }
  if (loss === 0) return 100
  const rs = (gain / 14) / (loss / 14)
  return Math.round(100 - 100 / (1 + rs))
})

const rsiState = computed(() => {
  const v = rsiValue.value
  if (v == null) return { cls: '', text: '' }
  if (v >= 70) return { cls: 'danger', text: '（超买区）' }
  if (v <= 30) return { cls: 'safe', text: '（超卖区）' }
  return { cls: '', text: '' }
})

function fmtN(v) {
  return v == null ? '—' : v
}

function scrollToRight() {
  nextTick(() => {
    if (scrollRef.value) scrollRef.value.scrollLeft = scrollRef.value.scrollWidth
  })
}

const flowRows = computed(() => {
  const f = detail.value?.flow
  if (!f?.available) return []
  return [
    { k: '主力净流入', v: f.main_net },
    { k: '超大单', v: f.super_net },
    { k: '大单', v: f.large_net },
    { k: '中单(散户)', v: f.mid_net },
    { k: '小单(散户)', v: f.small_net },
  ].filter((r) => r.v != null)
})

const flowMax = computed(() => Math.max(...flowRows.value.map((r) => Math.abs(r.v)), 1))

function fmtVol(v) {
  if (v == null) return '—'
  return v >= 1e4 ? (v / 1e4).toFixed(1) + '万' : v.toFixed(0)
}


function fmtYi(v) {
  if (v == null) return '—'
  return v >= 1e8 ? (v / 1e8).toFixed(2) + '亿' : v >= 1e4 ? (v / 1e4).toFixed(1) + '万' : v.toFixed(0)
}

// 图表几何：无滚动铺满模式——滚轮缩放调整可见根数，图表始终占满容器
const VIEW_W = 1000
const viewCount = ref(120)

const viewBars = computed(() => {
  const bars = detail.value?.bars || []
  const n = Math.min(viewCount.value, bars.length)
  const out = bars.slice(bars.length - n)
  if (selIdx.value >= out.length) selIdx.value = -1  // 缩放/切周期后选中越界自动复位
  return out
})

const viewStart = computed(() => (detail.value?.bars?.length || 0) - viewBars.value.length)

const chartMeta = computed(() => {
  const vb = viewBars.value
  const sp = (VIEW_W - 96) / Math.max(vb.length, 1)
  const w = VIEW_W
  if (!vb.length) return { spacing: sp, w, min: 0, max: 1, y: () => 10 }
  const values = detail.value.period === 'minute'
    ? vb.map((b) => b.close)
    : vb.flatMap((b) => [b.high, b.low])
  const max = Math.max(...values)
  const min = Math.min(...values)
  const range = max - min || 1
  return {
    spacing: sp,
    w,
    min,
    max,
    y: (v) => 10 + (max - v) / range * 200,
  }
})

function xOf(i) {
  const sp = chartMeta.value.spacing
  return i * sp + sp / 2 + 50
}

function tickLabel(dateStr) {
  const period = detail.value?.period
  if (period === 'minute') return dateStr                    // 分时：HH:MM
  if (period === 'monthly') return dateStr.slice(0, 7)       // 月K：2024-01
  const first = viewBars.value[0]?.date || ''
  const last = viewBars.value.at(-1)?.date || ''
  if (first.slice(0, 4) !== last.slice(0, 4)) return dateStr  // 跨年：显示完整日期（含年份）
  return dateStr.slice(5)                                     // 同年：MM-DD
}

function candleW() {
  return Math.max(1.5, chartMeta.value.spacing * 0.8)
}

// 鼠标滚轮缩放：调整可见根数（放大看最近几十根，缩小看全部铺满）
function onWheel(e) {
  e.preventDefault()
  const total = detail.value?.bars?.length || 0
  if (!total) return
  const factor = e.deltaY < 0 ? 1 / 1.25 : 1.25
  viewCount.value = Math.max(15, Math.min(total, Math.round(viewCount.value * factor)))
}

const chartW = computed(() => chartMeta.value.w)

function chartY(v) {
  return chartMeta.value.y(v)
}

const priceGrid = computed(() => {
  const { min, max, y } = chartMeta.value
  const out = []
  for (let i = 0; i < 5; i++) {
    const p = min + ((max - min) * i) / 4
    out.push({ p, y: y(p), label: p >= 100 ? p.toFixed(1) : p.toFixed(2) })
  }
  return out
})

const tradeMarkers = computed(() => {
  const marks = detail.value?.my_trades || []
  if (!marks.length || detail.value?.period === 'minute') return []
  const out = []
  marks.forEach((m) => {
    const idx = viewBars.value.findIndex((b) => b.date === m.date)
    if (idx >= 0) out.push({ ...m, idx })
  })
  return out
})

function markerPoints(m) {
  const x = xOf(m.idx)
  const y = chartY(m.price)
  const s = 6
  if (m.direction === 'buy') {
    return `${x},${y - s} ${x + s},${y + s} ${x - s},${y + s}`   // ▲ 买点
  }
  return `${x},${y + s} ${x - s},${y - s} ${x + s},${y - s}`     // ▼ 卖点
}

const lastPriceY = computed(() => {
  const bars = detail.value?.bars
  if (!bars?.length || detail.value.period === 'minute') return null
  return chartY(bars.at(-1).close)
})
const lastPriceLabel = computed(() => {
  const p = detail.value?.bars?.at(-1)?.close
  return p == null ? '' : (p >= 100 ? p.toFixed(1) : p.toFixed(2))
})

const adjust = ref(localStorage.getItem('quant_adjust') || 'qfq')

function setAdjust(a) {
  adjust.value = a
  localStorage.setItem('quant_adjust', a)
  if (detail.value?.product) loadDetail(detail.value.product.id, detail.value.period)
}

const selIdx = ref(-1)

const priceUp = computed(() => (detail.value?.rt?.change_pct ?? 0) >= 0)

const selBar = computed(() => {
  const bars = detail.value?.bars || []
  const idx = viewStart.value + selIdx.value
  if (selIdx.value < 0 || idx >= bars.length) return bars.at(-1) || null
  return bars[idx]
})

const selChg = computed(() => {
  const bars = detail.value?.bars || []
  const i = detail.value?.bars ? (selIdx.value >= 0 ? selIdx.value : bars.length - 1) : -1
  if (i <= 0 || !bars[i]) return '—'
  const prev = bars[i - 1].close
  return ((bars[i].close - prev) / prev * 100).toFixed(2) + '%'
})

const selX = computed(() => xOf(Math.max(selIdx.value, 0)))

function onLeave() {
  mouseY.value = null
}

function onChartEvt(e) {
  const rect = e.currentTarget.getBoundingClientRect()
  const svgX = ((e.clientX - rect.left) / rect.width) * VIEW_W
  const svgY = ((e.clientY - rect.top) / rect.height) * 240
  mouseY.value = Math.max(10, Math.min(210, svgY))
  const n = viewBars.value.length
  const j = Math.floor((svgX - 50) / chartMeta.value.spacing)
  selIdx.value = Math.max(0, Math.min(n - 1, j))
}

function onChartDown(e) { onChartEvt(e) }        // 按下即定位十字线
function onChartDrag(e) { if (e.buttons) onChartEvt(e) }  // 按住拖动持续跟随
function onChartUp() { /* 松开保持当前十字线位置 */ }

// 鼠标 Y 位置反算的价格（显示在十字线右端标签）
const mouseYPrice = computed(() => {
  if (mouseY.value == null) return null
  const { min, max } = chartMeta.value
  return max - ((mouseY.value - 10) / 200) * (max - min)
})

function volH(v, bars) {
  const max = Math.max(...bars.map((b) => b.volume)) || 1
  return Math.max(2, v / max * 55)
}

async function openDetail(p) {
  detail.value = { product: p, period: pendingPeriod || 'daily', loading: true, bars: [], data_source: '', rt: null, depth: null, flow: null, code: p.code, name: p.name }
  scrollTo(detailAnchor)
  await Promise.all([
    loadDetail(p.id, 'daily'),
    loadDepth(p.id),
    loadFlow(p.id),
  ])
  startAutoRefresh(p)
}

async function loadDepth(pid) {
  try {
    const { data } = await api.get(`/quant/depth/${pid}`)
    if (detail.value) detail.value.depth = data
  } catch { /* 静默 */ }
}

async function loadFlow(pid) {
  try {
    const { data } = await api.get(`/quant/fundflow/${pid}`)
    if (detail.value) detail.value.flow = data
  } catch { /* 静默 */ }
}

function startAutoRefresh(p) {
  clearInterval(refreshTimer)
  // 收盘后（数据冻结）不轮询——保持收盘时快照即可，开盘自动恢复
  const isMarketOpen = () => {
    const now = new Date()
    const day = now.getDay()
    const hm = now.getHours() * 60 + now.getMinutes()
    const am = hm >= 9 * 60 + 30 && hm <= 11 * 60 + 30
    const pm = hm >= 13 * 60 && hm <= 15 * 60
    return day >= 1 && day <= 5 && (am || pm)
  }
  refreshTimer = setInterval(() => {
    if (!isMarketOpen()) return  // 收盘/周末：跳过刷新，保持快照
    if (document.hidden) return  // 页面不可见时也跳过（省资源）
    if (detail.value && detail.value.code === p.code) {
      refreshRealtime(p.id)
      loadDepth(p.id)   // 盘口 TTL 15 秒，跟着实时条一起刷
    }
  }, 30000)
}

async function refreshRealtime(pid) {
  try {
    const { data } = await api.get(`/quant/realtime/${pid}`)
    if (detail.value) detail.value.rt = data
  } catch { /* 静默，下轮再试 */ }
}

async function loadDetail(pid, period) {
  if (!detail.value) return
  detail.value.loading = true
  detail.value.error = ''
  try {
    const { data } = await api.get(`/quant/kline/${pid}`, { params: { period, adjust: adjust.value } })
    detail.value.bars = data.bars
    detail.value.data_source = data.data_source
    selIdx.value = -1
    scrollToRight()
  } catch {
    detail.value.error = 'K线加载失败，请重试'
  } finally {
    detail.value.loading = false
  }
  viewCount.value = (detail.value?.bars || []).length || 120  // 默认全览铺满
}

async function setPeriod(period) {
  if (!detail.value) return
  detail.value.period = period
  viewCount.value = (detail.value.bars || []).length || 120  // 切周期默认全览铺满
  localStorage.setItem('quant_period', period)  // 记忆周期偏好
  await loadDetail(detail.value.product.id, period)
}

async function refreshRealtimeOnDemand() { /* 占位 */ }


function inWatchlist(pid) {
  return watchlist.value.some((p) => p.product_id === pid)
}

async function doSearch() {
  if (!searchQ.value) return
  searchBusy.value = true
  searchError.value = ''
  try {
    const { data } = await api.get('/products', { params: { search: searchQ.value, limit: 30 } })
    results.value = data
    if (!data.length) searchError.value = '没有匹配的标的，换个关键词试试'
  } catch {
    searchError.value = '搜索失败，请重试'
  } finally {
    searchBusy.value = false
  }
}

async function loadTempProfile(pid) {
  try {
    const { data } = await api.get(`/quant/profile/${pid}`)
    tempProfiles.value = [data, ...tempProfiles.value.filter((x) => x.product_id !== pid)].slice(0, 6)
    scrollTo(tempAnchor)
  } catch {
    searchError.value = '画像加载失败，请重试'
  }
}

async function loadWatchlist() {
  const { data } = await api.get('/watchlist')
  watchlist.value = data
  if (data.length) {
    wlLoading.value = true
    wlError.value = ''
    try {
      const { data: list } = await api.post('/quant/profiles', { ids: data.map((p) => p.product_id) })
      profiles.value = list
    } catch {
      wlError.value = '画像加载失败，请刷新重试'
    } finally {
      wlLoading.value = false
    }
  } else {
    profiles.value = []
  }
}

async function toggleWatchById(pid) {
  try {
    if (inWatchlist(pid)) {
      await api.delete(`/watchlist/${pid}`)
    } else {
      await api.post(`/watchlist/${pid}`)
    }
    await loadWatchlist()
  } catch {
    /* 自选操作失败静默，下次操作会同步 */
  }
}

function removeWatch(pid) {
  toggleWatchById(pid)
}

onMounted(() => {
  loadWatchlist()
  const savedPeriod = localStorage.getItem('quant_period')
  if (savedPeriod && !route.query.pid && !route.query.code) {
    pendingPeriod = savedPeriod  // 延迟到 openDetail 时应用（detail 此时还是 null）
  }
  handleQueryPid()
})

watch(() => detail.value?.product, (p) => {
  if (p) refreshRealtime(p.id)
})

watch(() => detail.value === null, (gone) => {
  if (gone) clearInterval(refreshTimer)  // 收起详情 → 停止实时轮询
})

onBeforeUnmount(() => {
  clearInterval(refreshTimer)
})
</script>

<style scoped>
.quant-page { display: grid; gap: 16px; }
.card { background: var(--bg-card); border-radius: 12px; padding: 22px; box-shadow: var(--shadow-card); }
.tip { color: var(--text-2); font-size: 13px; line-height: 1.8; margin: 8px 0 14px; }
.search-row { display: flex; gap: 10px; }
.search-row input { flex: 1; padding: 10px 14px; border: 1px solid var(--border-strong); border-radius: 8px; box-sizing: border-box; }
.btn { background: var(--btn-blue); color: #fff; border: 0; padding: 10px 26px; border-radius: 8px; cursor: pointer; }
.btn:disabled { background: var(--btn-blue); }
.error { color: #d33; font-size: 13px; margin-top: 10px; }
.label { font-size: 12px; color: var(--text-3); margin: 14px 0 6px; }
.results { display: grid; gap: 6px; }
.result-row { display: flex; justify-content: space-between; align-items: center; border: 1px solid var(--border); border-radius: 8px; padding: 8px 12px;
  cursor: pointer; }
.name b { margin-right: 4px; }
.badge { font-size: 11px; padding: 1px 8px; border-radius: 8px; margin-left: 6px; font-weight: 600; }
.badge.r1 { background: var(--tint-green); color: var(--c-green); }
.badge.r2 { background: var(--tint-blue); color: var(--c-blue); }
.badge.r3 { background: var(--tint-blue); color: var(--c-blue); }
.badge.r4 { background: var(--tint-amber); color: var(--c-amber); }
.badge.r5 { background: var(--tint-red); color: var(--c-red); }
.curated { font-size: 11px; color: var(--c-blue); background: var(--tint-blue); border-radius: 8px; padding: 1px 6px; margin-left: 4px; }
.ops { display: flex; align-items: center; gap: 10px; }
.price { font-size: 13px; color: var(--text-2); }
.adj-div { width: 1px; height: 16px; background: var(--border); margin: 0 6px; }
.mini { border: 1px solid var(--border-strong); background: var(--bg-card); border-radius: 8px; padding: 4px 12px; cursor: pointer; font-size: 12px; color: var(--text-2); }
.mini:hover { filter: brightness(1.12); }
.mini.star.on { background: var(--tint-amber); border-color: var(--tint-amber); color: var(--c-amber); }
.empty { color: var(--text-3); font-size: 14px; padding: 10px 0; }
.profiles { display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 14px; }
.profile { border: 1px solid var(--border); border-radius: 10px; padding: 14px; }
.p-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; }
.grid4 { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; margin-top: 8px; }
.grid4 .k { font-size: 11px; color: var(--text-3); }
.grid4 .v { font-size: 15px; font-weight: 700; margin-top: 2px; }
.up { color: var(--c-red); }
.down { color: var(--c-green); }
.flat { color: var(--text-3); }
.src { font-size: 11px; color: var(--text-3); margin-top: 10px; }
.detail-card { border: 1.5px solid var(--c-blue); }
.d-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; flex-wrap: wrap; }
.d-head h2 { font-size: 16px; margin-bottom: 6px; }
.d-ops { display: flex; gap: 6px; }
.d-ops .mini.on { background: var(--c-blue); border-color: var(--c-blue); color: #fff; }
.rt-strip { display: flex; flex-wrap: wrap; gap: 14px; font-size: 13px; color: var(--text-2); align-items: center; }
.rt-strip b { font-size: 16px; }
.rt-strip .hl { color: var(--c-blue); }
.rt-strip .live { color: var(--c-green); font-size: 11px; }
.rt-strip.off { color: var(--c-amber); font-size: 12px; }
.up { color: var(--c-red); }
.down { color: var(--c-green); }
.kline-src { font-size: 11px; color: var(--text-3); margin-bottom: 6px; }
.kline-dark { background: #0d1117; border-radius: 12px; padding: 14px 16px; }
.kq-bar { display: flex; justify-content: space-between; align-items: stretch; margin-bottom: 10px; }
.kq-price { flex: none; }
.kq-price .big { font-size: 34px; font-weight: 800; line-height: 1.1; font-variant-numeric: tabular-nums; }
.kq-price .chg { font-size: 13px; font-weight: 700; }
.kq-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 4px 20px; align-content: center; font-size: 12px; }
.kq-grid div { display: flex; gap: 8px; }
.kq-grid span { color: var(--text-3); }
.kq-grid b { font-weight: 600; font-variant-numeric: tabular-nums; }
.kq-grid .up { color: #ef5350; }
.kq-grid .down { color: #26a69a; }
.kq-grid .gold { color: #e3b341; }
.ma-legend { display: flex; flex-wrap: wrap; gap: 14px; font-size: 12px; color: var(--text-3); margin-bottom: 8px; }
.ma-legend .ml b { font-weight: 600; font-variant-numeric: tabular-nums; }
.chart-scroll { overflow-x: auto; scrollbar-width: none; }
.chart-scroll::-webkit-scrollbar { display: none; }
.sel-bar.dk { background: #161b22; border-color: #2a3140; color: #d5dae6; }
.sel-bar.dk .k { color: var(--text-3); }
.sel-bar.dk .up { color: #ef5350; }
.sel-bar.dk .down { color: #26a69a; }
.tlabel.dk { fill: #656d76; }
.plabel.dk { fill: #9ca3af; }

.vol-title { font-size: 11px; color: var(--text-3); margin: 4px 0 2px; }
.kline-note { font-size: 11px; color: var(--text-3); margin-top: 6px; }
.sel-bar { display: flex; flex-wrap: wrap; gap: 12px; background: var(--bg-subtle); border: 1px solid var(--border); border-radius: 8px; padding: 8px 12px; font-size: 13px; color: var(--text-1); margin-bottom: 8px; }
.sel-bar .k { color: var(--text-3); font-size: 11px; }
.plabel { font-size: 10px; fill: var(--text-3); }
.axis-tag { font-size: 11px; fill: #fff; font-weight: 700; }
.ind-toggle { display: inline-flex; align-items: center; gap: 3px; font-size: 12px; color: var(--text-2); cursor: pointer; }
.ind-toggle input { accent-color: var(--c-blue); }
.rsi { font-weight: 700; }
.rsi.safe { color: var(--c-green); }
.rsi.danger { color: var(--c-red); }
.macd-wrap { margin-top: 4px; }
.macd-legend { font-size: 11px; color: var(--text-3); }
.mini.kline { border-color: var(--c-blue); color: var(--c-blue); }
.idx-row { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px; margin-top: 10px; }
.idx { background: var(--bg-subtle); border: 1px solid var(--border); border-radius: 10px; padding: 10px 14px; }
.idx .k { font-size: 12px; color: var(--text-2); }
.idx .v { font-size: 20px; font-weight: 700; margin: 2px 0; }
.idx .c { font-size: 12px; }
.idx.flow { grid-column: span 1; }
.live { color: var(--c-green); font-size: 11px; }
.tlabel { font-size: 9px; fill: var(--text-3); }
.duo { display: grid; grid-template-columns: 1fr 1.4fr; gap: 18px; margin-top: 18px; }
@media (max-width: 800px) { .duo { grid-template-columns: 1fr; } }
.sub-t { font-weight: 700; font-size: 13px; margin-bottom: 8px; }
.depth-t { width: 100%; border-collapse: collapse; font-size: 13px; }
.depth-t td { padding: 3px 10px; border-bottom: 1px dashed var(--border); }
.depth-t .up td:first-child { color: var(--c-red); }
.depth-t .down td:first-child { color: var(--c-green); }
.frow { display: grid; grid-template-columns: 84px 1fr 76px; gap: 8px; align-items: center; margin-bottom: 6px; font-size: 12px; }
.frow .k { color: var(--text-2); }
.bar-wrap { background: var(--bg-subtle); border-radius: 4px; height: 12px; overflow: hidden; }
.bar { height: 100%; }
.bar.in { background: #f5b5b1; }
.bar.out { background: #a8d8b9; }
.empty { color: var(--text-3); font-size: 13px; }
.mini.ai-pop { color: var(--c-blue); margin-right: 8px; }
.mini.ai-pop:hover { background: var(--tint-blue); }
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
</style>
