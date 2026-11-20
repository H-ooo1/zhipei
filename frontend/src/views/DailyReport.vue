<template>
  <div class="daily">
    <div class="card">
      <div class="head">
        <h2>📊 市场日报</h2>
        <span class="date">{{ report.date || today }}</span>
        <span v-if="report.cached" class="cached">今日已生成（缓存）</span>
      </div>

      <p v-if="loading" class="empty">AI 正在汇总今日市场数据并撰写日评…（约 10~20 秒）</p>
      <p v-else-if="!report.available" class="empty">{{ report.message || '数据源暂不可用' }}</p>

      <template v-else>
        <!-- AI 日评 -->
        <div class="comment">
          <p class="c-k">🤖 AI 日评 <span class="src">来源：{{ report.source === 'ai' ? '大模型生成' : '规则模板（AI 服务降级）' }}</span></p>
          <p class="c-body">{{ report.comment }}</p>
        </div>

        <!-- 市场数据 -->
        <div class="sec">
          <p class="s-k">指数收盘</p>
          <div class="idx-row">
            <div v-for="i in report.market_ctx && idxList" :key="i.name" class="idx-chip">
              <span class="n">{{ i.name }}</span>
              <b :class="i.change_pct >= 0 ? 'up' : 'down'">{{ i.price }}</b>
              <span class="pct" :class="i.change_pct >= 0 ? 'up' : 'down'">{{ i.change_pct >= 0 ? '+' : '' }}{{ i.change_pct }}%</span>
            </div>
          </div>
        </div>

        <div class="sec" v-if="boards">
          <p class="s-k">领涨 / 领跌板块</p>
          <p class="line"><span class="lab up-l">领涨</span> {{ boards.gainers }}</p>
          <p class="line"><span class="lab down-l">领跌</span> {{ boards.losers || '—' }}</p>
        </div>

        <div class="sec" v-if="hotList">
          <p class="s-k">热门股 Top5</p>
          <div class="hot-row">
            <span v-for="h in hotList" :key="h.name" class="hot-chip">
              {{ h.name }} <b :class="h.change_pct >= 0 ? 'up' : 'down'">{{ h.change_pct >= 0 ? '+' : '' }}{{ h.change_pct }}%</b>
            </span>
          </div>
        </div>

        <p class="note">日报每日生成一次并缓存；数据来自腾讯/新浪行情源，AI 日评由大模型生成，不构成投资建议。</p>
      </template>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import api from '../api'

const report = reactive({ available: null, date: '', message: '', comment: '', source: '', cached: false, market_ctx: null })
const loading = ref(true)
const today = new Date().toISOString().slice(5, 10).replace('-', '-')

const idxList = computed(() => {
  const m = report.market_ctx?.['指数收盘']
  return m ? parsePairs(m, ['上证指数', '深证成指', '创业板指']) : []
})
const boards = computed(() => {
  const m = report.market_ctx || {}
  return m['领涨板块'] ? { gainers: m['领涨板块'], losers: m['领跌板块'] } : null
})
const hotList = computed(() => {
  const m = report.market_ctx?.['热门股']
  if (!m) return null
  return m.split('；').map((s) => {
    const mt = s.match(/(.+?) ([\d.]+)（([+\-]?[\d.]+)%）/)
    return mt ? { name: mt[1], price: mt[2], change_pct: parseFloat(mt[3]) } : null
  }).filter(Boolean)
})

function parsePairs(text, names) {
  return names.map((n) => {
    const mt = text.match(new RegExp(n + ' ([\\d.]+)（([+\\-]?[\\d.]+)%）'))
    return mt ? { name: n, price: mt[1], change_pct: parseFloat(mt[2]) } : { name: n, price: '—', change_pct: 0 }
  })
}

onMounted(async () => {
  try {
    const { data } = await api.get('/ai/daily-report')
    Object.assign(report, data)
  } catch { report.available = false; report.message = '加载失败，请刷新重试' }
  loading.value = false
})
</script>

<style scoped>
.card { background: var(--bg-card); border-radius: 14px; padding: 30px 34px; box-shadow: var(--shadow-card); }
.head { display: flex; align-items: baseline; gap: 14px; margin-bottom: 18px; }
h2 { font-size: 20px; }
.date { font-size: 14px; color: var(--text-2); font-variant-numeric: tabular-nums; }
.cached { font-size: 11px; color: var(--text-3); background: var(--bg-subtle); border-radius: 6px; padding: 2px 8px; }
.empty { color: var(--text-3); padding: 40px 0; text-align: center; }

.comment { background: var(--tint-blue); border-radius: 12px; padding: 16px 20px; margin-bottom: 20px; }
.c-k { font-size: 12px; color: var(--text-3); margin-bottom: 6px; }
.c-k .src { margin-left: 8px; }
.c-body { font-size: 15px; line-height: 1.9; color: var(--text-1); }

.sec { margin-bottom: 18px; }
.s-k { font-size: 13px; font-weight: 600; color: var(--text-2); margin-bottom: 8px; }
.idx-row { display: flex; flex-wrap: wrap; gap: 12px; }
.idx-chip { background: var(--bg-subtle); border-radius: 10px; padding: 8px 14px; display: flex; flex-direction: column; gap: 2px; min-width: 120px; }
.idx-chip .n { font-size: 12px; color: var(--text-2); }
.idx-chip b { font-size: 16px; font-variant-numeric: tabular-nums; }
.pct { font-size: 12px; }
.up { color: var(--c-red); }
.down { color: var(--c-green); }
.line { font-size: 13px; margin-bottom: 6px; line-height: 1.8; }
.lab { font-size: 12px; border-radius: 6px; padding: 2px 8px; margin-right: 8px; }
.up-l { background: var(--tint-red); color: var(--c-red); }
.down-l { background: var(--tint-green); color: var(--c-green); }
.hot-row { display: flex; flex-wrap: wrap; gap: 10px; }
.hot-chip { background: var(--bg-subtle); border-radius: 10px; padding: 6px 12px; font-size: 13px; }
.hot-chip b { font-variant-numeric: tabular-nums; }
.note { font-size: 11px; color: var(--text-3); margin-top: 20px; }
</style>
