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
             :class="idx.change_pct >= 0 ? 'red-bg' : 'green-bg'">
          <p class="k">{{ idx.name }}</p>
          <p class="v" :class="idx.change_pct >= 0 ? 'up' : 'down'">{{ idx.price }}</p>
          <p class="c" :class="idx.change_pct >= 0 ? 'up' : 'down'">
            {{ idx.change_pct >= 0 ? '+' : '' }}{{ idx.change_pct }}%
          </p>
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
.idx { background: var(--bg-subtle); border: 1px solid var(--border); border-radius: 10px; padding: 10px 14px; }
.idx.red-bg { background: var(--tint-red); border-color: rgba(217, 83, 79, .3); }
.idx.green-bg { background: var(--tint-green); border-color: rgba(33, 160, 90, .3); }
.idx .k { font-size: 12px; color: var(--text-2); }
.idx .v { font-size: 20px; font-weight: 700; margin: 2px 0; }
.idx .c { font-size: 12px; }
.idx .row { display: flex; justify-content: space-between; align-items: center; font-size: 12px; padding: 2px 0; }
.sector-duo { display: flex; flex-direction: column; gap: 4px; }
.sd-div { height: 1px; background: var(--border); margin: 2px 0; }
.sd-half .k { font-weight: 600; }
.idx .row span:first-child { color: var(--text-2); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.up { color: var(--c-red); }
.down { color: var(--c-green); }
</style>
