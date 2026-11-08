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
        <div v-for="p in results" :key="p.id" class="result-row">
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
    <div v-if="detail" class="card detail-card">
      <div class="d-head">
        <div>
          <h2>{{ detail.code }} {{ detail.name }} · K线与实时行情</h2>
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
          <button class="mini" :class="{ on: detail.period === 'minute' }" @click="setPeriod('minute')">分时</button>
          <button class="mini" @click="detail = null">收起</button>
        </div>
      </div>

      <p v-if="detail.loading" class="empty">K线数据加载中…</p>
      <p v-else-if="detail.error" class="error">{{ detail.error }}</p>
      <template v-else>
        <p class="kline-src">数据源：{{ detail.data_source.startsWith('akshare') ? '东方财富真实行情' : '模拟K线（源不可用已降级）' }}</p>
        <!-- 蜡烛图 -->
        <svg :viewBox="`0 0 ${detail.bars.length * 8 + 50} 220`" width="100%" height="220" preserveAspectRatio="none">
          <g v-for="(c, i) in detail.bars" :key="i">
            <line :x1="i * 8 + 54" :x2="i * 8 + 54"
                  :y1="yPrice(c.high, detail.bars)" :y2="yPrice(c.low, detail.bars)"
                  :stroke="c.close >= c.open ? '#d9534f' : '#21a05a'" stroke-width="1" />
            <rect :x="i * 8 + 50" :width="8"
                  :y="yPrice(Math.max(c.open, c.close), detail.bars)"
                  :height="Math.max(1, Math.abs(yPrice(c.open, detail.bars) - yPrice(c.close, detail.bars)))"
                  :fill="c.close >= c.open ? '#d9534f' : '#21a05a'" />
          </g>
        </svg>
        <!-- 成交量柱 -->
        <p class="vol-title">成交量</p>
        <svg :viewBox="`0 0 ${detail.bars.length * 8 + 50} 60`" width="100%" height="60" preserveAspectRatio="none">
          <rect v-for="(c, i) in detail.bars" :key="i" :x="i * 8 + 50" width="8"
                :y="60 - volH(c.volume, detail.bars)" :height="volH(c.volume, detail.bars)"
                :fill="c.close >= c.open ? '#d9534f' : '#21a05a'" opacity="0.7" />
        </svg>
        <p class="kline-note">红=收涨，绿=收跌；上图为{{ detail.period === 'daily' ? '日K（近120个交易日，前复权）' : '1分钟分时（当日）' }}，下图为对应成交量。</p>
      </template>
    </div>

    <div class="card">
      <h2>我的自选（{{ watchlist.length }}）</h2>
      <p class="tip">自选标的的画像自动加载（单次最多 30 只）；首次拉取历史行情约需十几秒，之后 1 小时内走缓存。</p>
      <p v-if="!watchlist.length" class="empty">自选为空。搜索标的并「☆ 加自选」后，画像会出现在这里。</p>
      <p v-else-if="wlLoading" class="empty">画像加载中…</p>
      <p v-else-if="wlError" class="error">{{ wlError }}</p>
      <div v-else class="profiles">
        <ProfileCard v-for="q in profiles" :key="q.product_id" :q="q"
                     :watching="true" @toggle="removeWatch(q.product_id)" />
      </div>
    </div>

    <ProfileCard v-for="q in tempProfiles" :key="'t' + q.product_id" :q="q"
                 :watching="inWatchlist(q.product_id)" @toggle="toggleWatchById(q.product_id)" />
  </div>
</template>

<script setup>
import { defineComponent, h, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import api from '../api'

// 单品画像卡片（页内复用的轻量组件）
const ProfileCard = defineComponent({
  name: 'ProfileCard',
  props: { q: { type: Object, required: true }, watching: Boolean },
  emits: ['toggle'],
  setup(props, { emit }) {
    const pct = (v) => (v * 100).toFixed(1) + '%'
    const sparkPoints = (arr, w, hh) => {
      const min = Math.min(...arr)
      const max = Math.max(...arr)
      const range = max - min || 1
      return arr.map((v, i) =>
        `${((i / (arr.length - 1)) * (w - 4) + 2).toFixed(1)},${(hh - 4 - ((v - min) / range) * (hh - 8)).toFixed(1)}`
      ).join(' ')
    }
    return () => h('div', { class: 'profile' }, [
      h('div', { class: 'p-head' }, [
        h('div', null, [
          h('b', null, `${props.q.code} ${props.q.name}`),
          h('span', { class: `badge r${props.q.risk_label[1]}` }, props.q.risk_label),
        ]),
        h('button', {
          class: ['mini', 'star', { on: props.watching }],
          onClick: () => emit('toggle'),
        }, props.watching ? '★ 移出自选' : '☆ 加自选'),
      ]),
      props.q.spark && props.q.spark.length > 1
        ? h('svg', { width: '100%', height: 56, preserveAspectRatio: 'none', viewBox: '0 0 300 56' }, [
            h('polyline', {
              points: sparkPoints(props.q.spark, 300, 56),
              fill: 'none',
              stroke: props.q.spark[props.q.spark.length - 1] >= props.q.spark[0] ? '#d9534f' : '#21a05a',
              'stroke-width': 2,
            }),
          ])
        : null,
      h('div', { class: 'grid4' }, [
        ['年化收益', pct(props.q.annual_return), props.q.annual_return >= 0 ? 'up' : 'down'],
        ['年化波动', pct(props.q.annual_vol), ''],
        ['最大回撤', '-' + pct(props.q.max_drawdown), 'down'],
        ['夏普比率', String(props.q.sharpe), props.q.sharpe >= 1 ? 'up' : 'flat'],
      ].map(([k, v, cls]) => h('div', null, [
        h('p', { class: 'k' }, k),
        h('p', { class: ['v', cls] }, v),
      ]))),
      h('p', { class: 'src' }, '数据源：' + (props.q.data_source.startsWith('akshare') ? '真实历史行情' : '模拟行情（源不可用已降级）')),
    ])
  },
})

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
let refreshTimer = null

function fmtYi(v) {
  if (v == null) return '—'
  return v >= 1e8 ? (v / 1e8).toFixed(2) + '亿' : v >= 1e4 ? (v / 1e4).toFixed(1) + '万' : v.toFixed(0)
}

function yPrice(v, bars) {
  const highs = bars.map((b) => b.high)
  const lows = bars.map((b) => b.low)
  const max = Math.max(...highs)
  const min = Math.min(...lows)
  const range = max - min || 1
  return 10 + (max - v) / range * 200
}

function volH(v, bars) {
  const max = Math.max(...bars.map((b) => b.volume)) || 1
  return Math.max(2, v / max * 55)
}

async function openDetail(p) {
  detail.value = { product: p, period: 'daily', loading: true, bars: [], data_source: '', rt: null, code: p.code, name: p.name }
  await loadDetail(p.id, 'daily')
  startAutoRefresh(p)
}

function startAutoRefresh(p) {
  clearInterval(refreshTimer)
  refreshTimer = setInterval(() => {
    if (detail.value && detail.value.code === p.code) refreshRealtime(p.id)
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
    const { data } = await api.get(`/quant/kline/${pid}`, { params: { period } })
    detail.value.bars = data.bars
    detail.value.data_source = data.data_source
  } catch {
    detail.value.error = 'K线加载失败，请重试'
  } finally {
    detail.value.loading = false
  }
}

async function setPeriod(period) {
  if (!detail.value) return
  detail.value.period = period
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

onMounted(loadWatchlist)

watch(() => detail.value?.product, (p) => {
  if (p) refreshRealtime(p.id)
})

onBeforeUnmount(() => clearInterval(refreshTimer))
</script>

<style scoped>
.quant-page { display: grid; gap: 16px; }
.card { background: #fff; border-radius: 12px; padding: 22px; box-shadow: 0 1px 4px rgba(0,0,0,.06); }
.tip { color: #5e6d82; font-size: 13px; line-height: 1.8; margin: 8px 0 14px; }
.search-row { display: flex; gap: 10px; }
.search-row input { flex: 1; padding: 10px 14px; border: 1px solid #dcdfe6; border-radius: 8px; box-sizing: border-box; }
.btn { background: #1a56db; color: #fff; border: 0; padding: 10px 26px; border-radius: 8px; cursor: pointer; }
.btn:disabled { background: #5a7fd6; }
.error { color: #d33; font-size: 13px; margin-top: 10px; }
.label { font-size: 12px; color: #8492a6; margin: 14px 0 6px; }
.results { display: grid; gap: 6px; }
.result-row { display: flex; justify-content: space-between; align-items: center; border: 1px solid #eef1f5; border-radius: 8px; padding: 8px 12px; }
.name b { margin-right: 4px; }
.badge { font-size: 11px; padding: 1px 8px; border-radius: 8px; margin-left: 6px; font-weight: 600; }
.badge.r1 { background: #eef8f0; color: #237a48; }
.badge.r2 { background: #e8f4fb; color: #1677a3; }
.badge.r3 { background: #e8f0fe; color: #1a56db; }
.badge.r4 { background: #fdf6ec; color: #b8860b; }
.badge.r5 { background: #fef0f0; color: #d9534f; }
.curated { font-size: 11px; color: #1a56db; background: #e8f0fe; border-radius: 8px; padding: 1px 6px; margin-left: 4px; }
.ops { display: flex; align-items: center; gap: 10px; }
.price { font-size: 13px; color: #5e6d82; }
.mini { border: 1px solid #dcdfe6; background: #fff; border-radius: 8px; padding: 4px 12px; cursor: pointer; font-size: 12px; color: #5e6d82; }
.mini.star.on { background: #fdf6ec; border-color: #ecd9b0; color: #b8860b; }
.empty { color: #8492a6; font-size: 14px; padding: 10px 0; }
.profiles { display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 14px; }
.profile { border: 1px solid #eef1f5; border-radius: 10px; padding: 14px; }
.p-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; }
.grid4 { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; margin-top: 8px; }
.grid4 .k { font-size: 11px; color: #8492a6; }
.grid4 .v { font-size: 15px; font-weight: 700; margin-top: 2px; }
.up { color: #d9534f; }
.down { color: #21a05a; }
.flat { color: #8492a6; }
.src { font-size: 11px; color: #8492a6; margin-top: 10px; }
.detail-card { border: 1.5px solid #1a56db; }
.d-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; flex-wrap: wrap; }
.d-head h2 { font-size: 17px; margin-bottom: 6px; }
.d-ops { display: flex; gap: 6px; }
.d-ops .mini.on { background: #1a56db; border-color: #1a56db; color: #fff; }
.rt-strip { display: flex; flex-wrap: wrap; gap: 14px; font-size: 13px; color: #5e6d82; align-items: center; }
.rt-strip b { font-size: 16px; }
.rt-strip .hl { color: #1a56db; }
.rt-strip .live { color: #21a05a; font-size: 11px; }
.rt-strip.off { color: #b8860b; font-size: 12px; }
.up { color: #d9534f; }
.down { color: #21a05a; }
.kline-src { font-size: 11px; color: #8492a6; margin-bottom: 6px; }
.vol-title { font-size: 11px; color: #8492a6; margin: 4px 0 2px; }
.kline-note { font-size: 11px; color: #8492a6; margin-top: 6px; }
.mini.kline { border-color: #1a56db; color: #1a56db; }
</style>
