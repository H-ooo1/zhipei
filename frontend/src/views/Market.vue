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
          <p class="status" :class="data.status.label">{{ data.status.label }}</p>
          <p class="date">{{ data.status.date }}</p>
        </div>
        <div v-if="data.fund_flow" class="fund">
          <p class="v" :class="data.fund_flow.today >= 0 ? 'up' : 'down'">
            {{ data.fund_flow.today >= 0 ? '+' : '' }}{{ fmtYi(data.fund_flow.today) }}
          </p>
          <p class="k">大盘主力资金净流入</p>
        </div>
      </div>

      <div class="idx-cards">
        <div v-for="idx in data.indices.indices" :key="idx.name" class="idx-card"
             :class="idx.change_pct >= 0 ? 'red-bg' : 'green-bg'">
          <p class="name">{{ idx.name }}</p>
          <p class="price" :class="idx.change_pct >= 0 ? 'up' : 'down'">{{ idx.price }}</p>
          <p class="chg" :class="idx.change_pct >= 0 ? 'up' : 'down'">
            {{ idx.change_pct >= 0 ? '+' : '' }}{{ idx.change_pct }}%
          </p>
        </div>
      </div>

      <template v-if="data.advance_decline">
        <div class="ad-row">
          <span class="down">跌{{ data.advance_decline.down }}</span>
          <span class="flat">{{ data.advance_decline.flat }} 平</span>
          <span class="up">涨{{ data.advance_decline.up }}</span>
        </div>
        <div class="ad-bar">
          <div class="seg green" :style="{ width: adWidth.down + '%' }"></div>
          <div class="seg gray" :style="{ width: adWidth.flat + '%' }"></div>
          <div class="seg red" :style="{ width: adWidth.up + '%' }"></div>
        </div>
        <p class="amount">
          今日成交额总计 <b>{{ fmtYi(data.advance_decline.total_amount) }}</b>
          <span v-if="data.fund_flow?.today != null && data.fund_flow?.yesterday != null" class="k">
            （上一交易日主力净流入 {{ fmtYi(data.fund_flow.yesterday) }}）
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
          <button :class="{ active: boardType === 'concept' }" @click="boardType = 'concept'">概念</button>
        </div>
      </div>
      <p class="tip">全部板块按涨跌幅排序，红涨绿跌，可作为选股参考。</p>

      <template v-if="boardType === 'industry'">
        <p v-if="!data.boards.available" class="empty">{{ data.boards.message || '板块数据不可用' }}</p>
        <div v-else class="board-grid">
          <div v-for="b in data.boards.all" :key="b.name" class="board"
               :class="b.change_pct >= 0 ? 'red-bg' : 'green-bg'" :title="b.name">
            <span class="bname">{{ b.name }}</span>
            <span class="bpct" :class="b.change_pct >= 0 ? 'up' : 'down'">
              {{ b.change_pct >= 0 ? '+' : '' }}{{ b.change_pct.toFixed(2) }}%
            </span>
          </div>
        </div>
      </template>
      <template v-else>
        <p v-if="!data.concepts.available" class="empty">{{ data.concepts.message || '概念板块数据不可用' }}</p>
        <div v-else class="board-grid">
          <div v-for="b in data.concepts.all" :key="b.name" class="board"
               :class="b.change_pct >= 0 ? 'red-bg' : 'green-bg'" :title="b.name">
            <span class="bname">{{ b.name }}</span>
            <span class="bpct" :class="b.change_pct >= 0 ? 'up' : 'down'">
              {{ b.change_pct >= 0 ? '+' : '' }}{{ b.change_pct.toFixed(2) }}%
            </span>
          </div>
        </div>
      </template>
    </div>

    <!-- 个股 -->
    <div v-else class="card">
      <h2>个股涨跌幅榜（全 A 股实时）</h2>
      <p class="tip">来自全市场实时快照，与交易页可搜索的标的同源。</p>
      <div class="rank-duo">
        <div>
          <p class="rank-t up">涨幅榜 TOP15</p>
          <table>
            <tr v-for="s in data.stock_rank.gainers" :key="s.code" class="stock-row" @click="viewStock(s.pid)">
              <td><b>{{ s.code }}</b> {{ s.name }}</td>
              <td>{{ s.price }}</td>
              <td class="up">+{{ s.change_pct }}%</td>
            </tr>
          </table>
        </div>
        <div>
          <p class="rank-t down">跌幅榜 TOP15</p>
          <table>
            <tr v-for="s in data.stock_rank.losers" :key="s.code" class="stock-row" @click="viewStock(s.pid)">
              <td><b>{{ s.code }}</b> {{ s.name }}</td>
              <td>{{ s.price }}</td>
              <td class="down">{{ s.change_pct }}%</td>
            </tr>
          </table>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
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
  const yi = Math.abs(v) >= 1e8 ? v / 1e8 : v
  const s = Math.abs(yi) >= 100 ? yi.toFixed(0) : yi.toFixed(2)
  return s + '亿'
}

async function load() {
  try {
    const { data: d } = await api.get('/quant/market-tabs')
    data.value = d
  } catch { /* 静默，下轮刷新 */ }
}

onMounted(() => {
  load()
  timer = setInterval(load, 60000)
})

onBeforeUnmount(() => clearInterval(timer))
</script>

<style scoped>
.market-page { display: grid; gap: 16px; }
.tabs { display: flex; gap: 8px; }
.tabs button { flex: 1; border: 0; background: #fff; color: #5e6d82; padding: 12px 0; border-radius: 12px; cursor: pointer; font-size: 16px; font-weight: 600; box-shadow: 0 1px 4px rgba(0,0,0,.06); }
.tabs button.active { background: #1a56db; color: #fff; }
.card { background: #fff; border-radius: 12px; padding: 22px; box-shadow: 0 1px 4px rgba(0,0,0,.06); }
.b-head { display: flex; justify-content: space-between; align-items: center; }
.sub-tabs { display: flex; gap: 6px; }
.sub-tabs button { border: 1px solid #dcdfe6; background: #fff; color: #5e6d82; padding: 4px 16px; border-radius: 14px; cursor: pointer; font-size: 12px; }
.sub-tabs button.active { background: #1a56db; border-color: #1a56db; color: #fff; }
.status-row { display: flex; justify-content: space-between; align-items: center; }
.status { font-size: 22px; font-weight: 700; }
.date { color: #5e6d82; font-size: 13px; margin-top: 2px; }
.fund { text-align: right; }
.fund .v { font-size: 22px; font-weight: 700; }
.fund .k { font-size: 12px; color: #5e6d82; }
.idx-cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px; margin-top: 18px; }
.idx-card { border-radius: 12px; padding: 16px; text-align: center; }
.idx-card.red-bg { background: #fdeeee; border: 1px solid #f0c4c4; }
.idx-card.green-bg { background: #eef8f0; border: 1px solid #b7dfc2; }
.idx-card .name { font-size: 14px; color: #5e6d82; }
.idx-card .price { font-size: 24px; font-weight: 700; margin: 4px 0; }
.idx-card .chg { font-size: 13px; font-weight: 600; }
.up { color: #d9534f; }
.down { color: #21a05a; }
.flat { color: #8492a6; }
.ad-row { display: flex; justify-content: space-between; margin-top: 20px; font-size: 16px; font-weight: 600; }
.ad-bar { display: flex; height: 8px; border-radius: 4px; overflow: hidden; margin-top: 8px; }
.seg.green { background: #21a05a; }
.seg.red { background: #d9534f; }
.seg.gray { background: #c4cfe0; }
.amount { margin-top: 12px; font-size: 14px; color: #1f2d3d; }
.amount .k { color: #8492a6; font-size: 12px; }
.tip { color: #5e6d82; font-size: 13px; margin: 6px 0 12px; }
.empty { color: #8492a6; font-size: 14px; padding: 8px 0; }
.board-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); gap: 10px; }
.board { display: flex; justify-content: space-between; align-items: center; gap: 8px; border-radius: 10px; padding: 10px 14px; min-width: 0; background: #f7f9fc; border: 1px solid #eef1f5; }
.board .bname { color: #1f2d3d; font-size: 14px; font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.board .bpct { font-size: 13px; font-weight: 700; flex: none; padding: 3px 10px; border-radius: 14px; font-variant-numeric: tabular-nums; }
.board .bpct.up { background: #fde3e1; color: #c0392b; }
.board .bpct.down { background: #ddf2e4; color: #199457; }
.board.red-bg, .board.green-bg { background: #f7f9fc; border: 1px solid #eef1f5; }
.rank-duo { display: grid; grid-template-columns: 1fr 1fr; gap: 20px; }
@media (max-width: 800px) { .rank-duo { grid-template-columns: 1fr; } }
.rank-t { font-weight: 700; font-size: 14px; margin-bottom: 8px; }
.rank-duo table { width: 100%; border-collapse: collapse; font-size: 13px; }
.rank-duo td { padding: 4px 6px; border-bottom: 1px dashed #eef1f5; }
.stock-row { cursor: pointer; }
.stock-row:hover { background: #f2f6ff; }
.rank-duo td:first-child { max-width: 220px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
</style>
