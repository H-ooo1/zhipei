<template>
  <div class="mo">
    <div class="mo-head">
      <h2>市场概览</h2>
      <span class="asof">📅 数据更新于 {{ market?.as_of || '—' }}</span>
      <span v-if="marketOpen" class="live">● 每分钟自动刷新</span>
      <span v-else class="frozen">❄ 已收盘 · 保持收盘数据</span>
    </div>
    <div v-if="!market" class="sk-wrap">
      <div class="skeleton skeleton-line" style="width: 40%"></div>
      <div class="sk-grid">
        <div v-for="i in 6" :key="i" class="skeleton skeleton-card"></div>
      </div>
    </div>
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

        </div>

      </div>

      <!-- 双面板：板块强弱 | 主力资金 -->
      <div class="panels">
        <div class="panel">
          <p class="p-title">板块强弱
            <span class="p-src">{{ market.sectors.source === 'sina' ? '新浪' : '东财' }}</span>
            <span v-if="market.sectors.stale_since" class="p-stale">⚠ 数据截至 {{ market.sectors.stale_since.slice(5, 16).replace('T', ' ') }}</span>
          </p>
          <div class="p-cols">
            <div class="p-col">
              <p class="p-k up">▲ 领涨</p>
              <div v-for="s in (market.sectors.top_gainers || []).slice(0, 5)" :key="s.name" class="row">
                <span>{{ s.name }}</span><span class="c up">+{{ fmtPct(s.change_pct) }}%</span>
              </div>
            </div>
            <div class="p-col">
              <p class="p-k down">▼ 领跌</p>
              <div v-for="s in (market.sectors.top_losers || []).slice(0, 5)" :key="'l' + s.name" class="row">
                <span>{{ s.name }}</span><span class="c down">-{{ fmtPct(s.change_pct) }}%</span>
              </div>
            </div>
          </div>
        </div>
        <div class="panel">
          <p class="p-title">主力资金 <span class="p-src">东财快照</span></p>
          <div class="p-cols">
            <div class="p-col">
              <p class="p-k up">净流入</p>
              <div v-for="s in (market.sector_flow.top_inflow || []).slice(0, 5)" :key="s.name" class="row">
                <span>{{ s.name }}</span><span class="c up">{{ s.main_net >= 0 ? '+' : '' }}{{ fmtYi(s.main_net) }}</span>
              </div>
            </div>
            <div class="p-col">
              <p class="p-k down">净流出</p>
              <div v-for="s in (market.sector_flow.top_outflow || []).slice(0, 5)" :key="'o' + s.name" class="row">
                <span>{{ s.name }}</span><span class="c down">{{ fmtYi(s.main_net) }}</span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </template>
    <p v-else class="empty">{{ market.indices?.message || '行情源不可用，稍后自动重试' }}</p>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import api from '../api'

const market = ref(null)
const marketOpen = computed(() => {
  const now = new Date()
  const day = now.getDay()
  const hm = now.getHours() * 60 + now.getMinutes()
  const am = hm >= 9 * 60 + 30 && hm <= 11 * 60 + 30
  const pm = hm >= 13 * 60 && hm <= 15 * 60
  return day >= 1 && day <= 5 && (am || pm)
})

let timer = null

function fmtPct(v) {
  return v == null ? '—' : Math.abs(v).toFixed(2)  // 纯数字不带%（%由模板拼）；符号由符号列/前缀表达
}

function fmtYi(v) {
  if (v == null) return '—'
  const a = Math.abs(v)
  const sign = v >= 0 ? '' : '-'
  const yi = a / 1e8
  return sign + (a >= 1e8 ? yi.toFixed(2) + '亿' : a >= 1e4 ? (a / 1e4).toFixed(1) + '万' : a.toFixed(0))
}

async function load() {
  try {
    const { data } = await api.get('/quant/market-overview')
    market.value = data
  } catch { /* 概览失败静默，下轮刷新 */ }
}

onMounted(() => {
  load()
  timer = setInterval(() => {
    if (!marketOpen.value || document.hidden) return  // 收盘/周末/后台：保持快照
    load()
  }, 60000)
})

onBeforeUnmount(() => clearInterval(timer))
</script>

<style scoped>
.mo-head { display: flex; align-items: baseline; gap: 10px; margin-bottom: 4px; }
.mo-head h2 { font-size: 16px; }
.live { color: var(--c-green); font-size: 11px; }
.empty { color: var(--text-3); font-size: 13px; padding: 6px 0; }
.sk-wrap { margin-top: 8px; }
.sk-grid { display: grid; grid-template-columns: repeat(6, 1fr); gap: 10px; }
.idx-row { display: grid; grid-template-columns: repeat(6, 1fr); gap: 10px; margin-top: 8px; }
.panels { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-top: 12px; }
.panel { background: var(--bg-subtle); border: 1px solid var(--border); border-radius: 10px; padding: 12px 16px; }
.p-title { font-size: 13px; font-weight: 600; color: var(--text-2); margin-bottom: 8px; }
.p-stale { font-size: 11px; color: var(--c-amber); margin-left: 8px; }
.p-src { font-size: 11px; color: var(--text-3); font-weight: 400; margin-left: 6px; }
.p-cols { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
.p-k { font-size: 12px; font-weight: 600; margin-bottom: 4px; }
.panel .row { display: flex; justify-content: space-between; font-size: 12px; padding: 2px 0; }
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

.idx .row { display: flex; justify-content: space-between; align-items: center; font-size: 12px; padding: 2px 0; }
.idx .row span:first-child { color: var(--text-2); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.up { color: var(--c-red); }
.down { color: var(--c-green); }

<style scoped>
.asof { font-size: 12px; color: var(--text-3); margin-left: 12px; font-weight: 400; }
.frozen { font-size: 12px; color: var(--text-3); }
</style>

