<template>
  <div class="mo">
    <div class="mo-head">
      <h2>市场概览</h2>
      <span class="live">● 每分钟自动刷新</span>
    </div>
    <p v-if="!market" class="empty">市场概览加载中…</p>
    <template v-else-if="market.indices?.available">
      <div class="idx-row">
        <div v-for="idx in market.indices.indices" :key="idx.name" class="idx"
             :class="idx.change_pct >= 0 ? 'is-up' : 'is-down'">
          <p class="k">{{ idx.name }}</p>
          <div class="vline">
            <span class="v" :class="idx.change_pct >= 0 ? 'up' : 'down'">{{ idx.price }}</span>
            <span class="c" :class="idx.change_pct >= 0 ? 'up' : 'down'">
              {{ idx.change_pct >= 0 ? '▲' : '▼' }} {{ fmtPct(idx.change_pct) }}%
            </span>
          </div>
          <svg v-if="idx.spark && idx.spark.length >= 2" class="spark" viewBox="0 0 100 22" preserveAspectRatio="none">
            <path :d="sparkPath(idx.spark)" fill="none"
                  :stroke="idx.spark.at(-1) >= idx.spark[0] ? '#e0343c' : '#00a854'" stroke-width="2"/>
          </svg>
        </div>
        <div class="idx flow">
          <p class="k">板块主力净流入</p>
          <div v-for="s in (market.sector_flow.top_inflow || []).slice(0, 3)" :key="s.name" class="row">
            <span>{{ s.name }}</span><span class="c up">+{{ fmtYi(s.main_net) }}</span>
          </div>
          <div v-for="s in (market.sector_flow.top_outflow || []).slice(0, 3)" :key="'o' + s.name" class="row">
            <span>{{ s.name }}</span><span class="c down">{{ fmtYi(s.main_net) }}</span>
          </div>
        </div>
        <div class="idx sector-duo">
          <div class="sd-half">
            <p class="k">▲ 领涨板块</p>
            <div v-for="s in (market.sectors.top_gainers || []).slice(0, 3)" :key="s.name" class="row">
              <span>{{ s.name }}</span><span class="c up">+{{ fmtPct(s.change_pct) }}</span>
            </div>
          </div>
          <div class="sd-div"></div>
          <div class="sd-half">
            <p class="k">▼ 领跌板块</p>
            <div v-for="s in (market.sectors.top_losers || []).slice(0, 3)" :key="'l' + s.name" class="row">
              <span>{{ s.name }}</span><span class="c down">{{ fmtPct(s.change_pct) }}</span>
            </div>
          </div>
        </div>
      </div>
    </template>
    <p v-else class="empty">{{ market.indices?.message || '行情源不可用，稍后自动重试' }}</p>
  </div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'
import api from '../api'

const market = ref(null)
let timer = null

function fmtPct(v) {
  return v == null ? '—' : v.toFixed(2) + '%'
}

function sparkPath(vals) {
  const min = Math.min(...vals)
  const max = Math.max(...vals)
  const range = max - min || 1
  return vals.map((v, i) =>
    `${(i / (vals.length - 1)) * 96 + 2},${(20 - ((v - min) / range) * 16).toFixed(1)}`
  ).join(' ')
}

function fmtYi(v) {
  if (v == null) return '—'
  return v >= 1e8 ? (v / 1e8).toFixed(2) + '亿' : v >= 1e4 ? (v / 1e4).toFixed(1) + '万' : v.toFixed(0)
}

async function load() {
  try {
    const { data } = await api.get('/quant/market-overview')
    market.value = data
  } catch { /* 概览失败静默，下轮刷新 */ }
}

onMounted(() => {
  load()
  timer = setInterval(load, 60000)
})

onBeforeUnmount(() => clearInterval(timer))
</script>

<style scoped>
.mo-head { display: flex; align-items: baseline; gap: 10px; margin-bottom: 4px; }
.mo-head h2 { font-size: 16px; }
.live { color: var(--c-green); font-size: 11px; }
.empty { color: var(--text-3); font-size: 13px; padding: 6px 0; }
.idx-row { display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 10px; margin-top: 8px; }
.idx { position: relative; background: var(--bg-subtle); border: 1px solid var(--border);
  border-radius: 10px; padding: 10px 14px 10px 18px; overflow: hidden; }
.idx::before { content: ""; position: absolute; left: 0; top: 0; bottom: 0; width: 3px;
  background: var(--border-strong); }
.idx.is-up::before { background: var(--c-red); }
.idx.is-down::before { background: var(--c-green); }
.idx .k { font-size: 11px; color: var(--text-3); letter-spacing: .5px; }
.idx .vline { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; margin-top: 4px; }
.idx .v { font-size: 19px; font-weight: 700; font-variant-numeric: tabular-nums; }
.idx .c { font-size: 12px; font-weight: 600; white-space: nowrap; }
.idx .spark { width: 100%; height: 22px; margin-top: 6px; }
.idx .row { display: flex; justify-content: space-between; align-items: center; font-size: 12px; padding: 2px 0; }
.sector-duo { display: flex; flex-direction: column; gap: 4px; }
.sd-div { height: 1px; background: var(--border); margin: 2px 0; }
.sd-half .k { font-weight: 600; }
.idx .row span:first-child { color: var(--text-2); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.up { color: var(--c-red); }
.down { color: var(--c-green); }
</style>
