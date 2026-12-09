<template>
  <div class="profile">
    <div class="p-head">
      <div class="clickable" title="点击查看K线详情" @click="$emit('kline')">
        <b>{{ q.code }} {{ q.name }}</b>
        <span class="badge" :class="'r' + q.risk_label[1]">{{ q.risk_label }}</span>
      </div>
      <div class="p-ops">
        <button v-if="showKline" class="mini kline" @click="$emit('kline')">K线</button>
        <button class="mini trade" title="跳转交易页下单" @click="$emit('trade', q)">🛒 交易</button>
        <button class="mini star" :class="{ on: watching }" @click="$emit('toggle')">
          {{ watching ? '★ 移出自选' : '☆ 加自选' }}
        </button>
      </div>
    </div>
    <svg v-if="q.spark && q.spark.length > 1" width="100%" height="56" preserveAspectRatio="none"
         :viewBox="'0 0 300 56'">
      <polyline :points="sparkPoints(q.spark, 300, 56)" fill="none"
                :stroke="q.spark[q.spark.length - 1] >= q.spark[0] ? 'var(--c-red)' : 'var(--c-green)'" stroke-width="2"/>
    </svg>
    <div class="grid4">
      <div><p class="k">年化收益</p><p class="v" :class="q.annual_return >= 0 ? 'up' : 'down'">{{ pct(q.annual_return) }}</p></div>
      <div><p class="k">年化波动</p><p class="v">{{ pct(q.annual_vol) }}</p></div>
      <div><p class="k">最大回撤</p><p class="v down">{{ '-' + pct(q.max_drawdown) }}</p></div>
      <div><p class="k">夏普比率</p><p class="v" :class="q.sharpe >= 1 ? 'up' : 'flat'">{{ q.sharpe }}</p></div>
    </div>
    <p class="src">数据源：{{ q.data_source.startsWith('akshare') ? '真实历史行情' : '模拟行情（源不可用已降级）' }}</p>
  </div>
</template>

<script setup>
defineProps({
  q: { type: Object, required: true },
  watching: Boolean,
  showKline: Boolean,
})

defineEmits(['toggle', 'kline'])

const pct = (v) => (v * 100).toFixed(1) + '%'

const sparkPoints = (arr, w, h) => {
  const min = Math.min(...arr)
  const max = Math.max(...arr)
  const range = max - min || 1
  return arr.map((v, i) =>
    `${((i / (arr.length - 1)) * (w - 4) + 2).toFixed(1)},${(h - 4 - ((v - min) / range) * (h - 8)).toFixed(1)}`
  ).join(' ')
}
</script>

<style scoped>
.profile { border: 1px solid var(--border); border-radius: 10px; padding: 14px; }
.p-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; }
.p-ops { display: flex; gap: 6px; }
.clickable { cursor: pointer; }
.clickable:hover b { text-decoration: underline; }
.mini { border: 1px solid var(--border-strong); background: var(--bg-card); border-radius: 8px; padding: 4px 12px; cursor: pointer; font-size: 12px; color: var(--text-2); }
.mini.kline { border-color: var(--c-blue); color: var(--c-blue); }
.mini.star.on { background: var(--tint-amber); border-color: var(--tint-amber); color: var(--c-amber); }
.badge { font-size: 11px; padding: 1px 8px; border-radius: 8px; margin-left: 6px; font-weight: 600; }
.badge.r1 { background: var(--tint-green); color: var(--c-green); }
.badge.r2 { background: var(--tint-blue); color: var(--c-blue); }
.badge.r3 { background: var(--tint-blue); color: var(--c-blue); }
.badge.r4 { background: var(--tint-amber); color: var(--c-amber); }
.badge.r5 { background: var(--tint-red); color: var(--c-red); }
.grid4 { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; margin-top: 8px; }
.grid4 .k { font-size: 11px; color: var(--text-3); }
.grid4 .v { font-size: 15px; font-weight: 700; margin-top: 2px; }
.up { color: var(--c-red); }
.down { color: var(--c-green); }
.flat { color: var(--text-3); }
.src { font-size: 11px; color: var(--text-3); margin-top: 10px; }
</style>
